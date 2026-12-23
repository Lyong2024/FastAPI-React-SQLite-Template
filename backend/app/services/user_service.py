"""用户服务：创建/更新/删除用户、密码、角色分配（规划文档 §5.2/§6.2）。

防提权规则（服务层强制）：
- 非 superuser 不得修改 ``is_superuser=true`` 的账号，也不得传 ``is_superuser`` 字段；
- 非 superuser 不得分配/移除 ``super_admin`` 角色；
- 禁止自删（文案对任何人适用，§8 兼容表）。

``is_active`` 置 false、``delete_user`` 均递增 ``token_version`` 使旧令牌失效（§5.1）。
"""

from dataclasses import replace
from datetime import UTC, datetime
from logging import getLogger
from uuid import UUID, uuid4

from app.cache.permission_cache import PermissionCache
from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PasswordTooShortError,
    RuleViolationError,
)
from app.core.security import get_password_hash, verify_password
from app.domain.entities import RoleEntity, UserEntity
from app.repositories.ports import UnitOfWork
from app.schemas.user import UpdatePassword, UserCreate, UserUpdate, UserUpdateMe

logger = getLogger(__name__)

SUPER_ADMIN_CODE = "super_admin"


def _default_role_or_none(uow: UnitOfWork) -> RoleEntity | None:
    """按 ``settings.DEFAULT_USER_ROLE_CODE`` 查找默认角色；缺失返回 None。"""
    return uow.roles.get_by_code(settings.DEFAULT_USER_ROLE_CODE)


def create_user(
    uow: UnitOfWork, dto: UserCreate, *, is_self_signup: bool = False
) -> UserEntity:
    """创建用户并绑定默认角色（D-07）。

    ``is_self_signup``（signup/私有注册入口）与管理入口的重复邮箱文案不同，
    与模板旧路由逐字一致（§8.1）。
    """
    if uow.users.get_by_email(dto.email) is not None:
        if is_self_signup:
            raise RuleViolationError(
                "The user with this email already exists in the system"
            )
        raise RuleViolationError(
            "The user with this email already exists in the system."
        )
    user = UserEntity(
        id=uuid4(),
        email=dto.email,
        hashed_password=get_password_hash(dto.password),
        is_active=dto.is_active,
        is_superuser=dto.is_superuser,
        full_name=dto.full_name,
        department_id=dto.department_id,
        created_at=datetime.now(UTC),
    )
    user = uow.users.add(user)
    default_role = _default_role_or_none(uow)
    if default_role is None:
        logger.warning(
            "Default role %r missing; user %s created without role",
            settings.DEFAULT_USER_ROLE_CODE,
            user.id,
        )
    else:
        uow.users.set_roles(user.id, [default_role.id])
    uow.commit()
    return user


def update_me(uow: UnitOfWork, user: UserEntity, dto: UserUpdateMe) -> UserEntity:
    """更新当前用户资料（full_name/email）；邮箱冲突 409。"""
    if dto.email is not None and dto.email != user.email:
        existing = uow.users.get_by_email(dto.email)
        if existing is not None:
            raise ConflictError("User with this email already exists")
    updated = replace(user, **dto.model_dump(exclude_unset=True))
    uow.users.save(updated)
    uow.commit()
    return updated


def update_password(
    uow: UnitOfWork, user: UserEntity, dto: UpdatePassword
) -> UserEntity:
    """修改当前用户密码；成功后 ``token_version += 1``（当前令牌失效）。"""
    # pydantic 已校验长度 ≥8；此处仅防直接调用服务层绕过
    if len(dto.new_password) < 8:
        raise PasswordTooShortError("Password too short")
    is_correct, updated_hash = verify_password(
        dto.current_password, user.hashed_password
    )
    if not is_correct:
        raise RuleViolationError("Incorrect password")
    if updated_hash is not None:
        user = replace(user, hashed_password=updated_hash)
        uow.users.save(user)
    if dto.current_password == dto.new_password:
        raise RuleViolationError("New password cannot be the same as the current one")
    updated = replace(
        user,
        hashed_password=get_password_hash(dto.new_password),
        token_version=user.token_version + 1,
    )
    uow.users.save(updated)
    uow.commit()
    return updated


def update_user(
    uow: UnitOfWork,
    actor: UserEntity,
    user_id: UUID,
    dto: UserUpdate,
    *,
    cache: PermissionCache | None = None,
) -> UserEntity:
    """管理员更新用户；防提权与令牌版本规则见模块 docstring。"""
    target = uow.users.get(user_id)
    if target is None:
        raise NotFoundError("The user with this id does not exist in the system")
    fields = dto.model_dump(exclude_unset=True)
    if not actor.is_superuser and (target.is_superuser or dto.is_superuser is not None):
        raise ForbiddenError("The user doesn't have enough privileges")
    if dto.email is not None and dto.email != target.email:
        existing = uow.users.get_by_email(dto.email)
        if existing is not None:
            raise ConflictError("User with this email already exists")
    changes: dict[str, object] = {}
    if "email" in fields:
        changes["email"] = dto.email
    if "full_name" in fields:
        changes["full_name"] = dto.full_name
    if "is_active" in fields:
        changes["is_active"] = dto.is_active
    if "department_id" in fields:
        changes["department_id"] = dto.department_id
    if "password" in fields and dto.password is not None:
        changes["hashed_password"] = get_password_hash(dto.password)
    if actor.is_superuser and dto.is_superuser is not None:
        changes["is_superuser"] = dto.is_superuser
    if fields.get("is_active") is False and target.is_active:
        changes["token_version"] = target.token_version + 1
    updated = replace(target, **changes)  # type: ignore[arg-type]
    uow.users.save(updated)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return updated


def delete_user(
    uow: UnitOfWork,
    actor: UserEntity,
    user_id: UUID,
    *,
    cache: PermissionCache | None = None,
) -> None:
    """删除用户：先清空角色，再删除（条目由 FK CASCADE 级联）。"""
    target = uow.users.get(user_id)
    if target is None:
        raise NotFoundError("User not found")
    if user_id == actor.id and actor.is_superuser:
        # 仅超管自删保护（模板语义：普通用户可经 /users/me 自删；
        # 管理端点 /users/{id} 自删亦由路由层拦截超管场景）
        raise ForbiddenError("Super users are not allowed to delete themselves")
    if not actor.is_superuser and target.is_superuser:
        raise ForbiddenError("The user doesn't have enough privileges")
    uow.users.set_roles(user_id, [])
    uow.users.delete(user_id)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()


def list_users(
    uow: UnitOfWork,
    *,
    skip: int,
    limit: int,
    q: str | None = None,
    department_id: UUID | None = None,
) -> tuple[list[UserEntity], int]:
    """分页查询用户（q 匹配 email/full_name；department_id 过滤）。"""
    return uow.users.list(skip=skip, limit=limit, q=q, department_id=department_id)


def set_user_roles(
    uow: UnitOfWork,
    user_id: UUID,
    role_ids: list[UUID],
    *,
    actor: UserEntity,
    cache: PermissionCache | None = None,
) -> list[RoleEntity]:
    """全量替换用户角色；非 superuser 不得分配/移除 ``super_admin``（403）。"""
    # 去重且保持传入顺序
    unique_ids: list[UUID] = []
    seen: set[UUID] = set()
    for rid in role_ids:
        if rid not in seen:
            seen.add(rid)
            unique_ids.append(rid)
    roles: list[RoleEntity] = []
    for rid in unique_ids:
        role = uow.roles.get(rid)
        if role is None:
            raise RuleViolationError(f"Role not found: {rid}")
        roles.append(role)
    if not actor.is_superuser:
        if SUPER_ADMIN_CODE in {role.code for role in roles}:
            raise ForbiddenError("The user doesn't have enough privileges")
        for rid in uow.users.get_role_ids(user_id):
            current = uow.roles.get(rid)
            if current is not None and current.code == SUPER_ADMIN_CODE:
                raise ForbiddenError("The user doesn't have enough privileges")
    uow.users.set_roles(user_id, unique_ids)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return roles


def get_user_roles(uow: UnitOfWork, user_id: UUID) -> list[RoleEntity]:
    """查询用户当前角色列表。"""
    return uow.users.get_roles(user_id)
