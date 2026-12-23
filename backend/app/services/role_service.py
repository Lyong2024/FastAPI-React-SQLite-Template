"""角色服务：CRUD、权限/数据范围分配、防环（规划文档 §4.4/§4.5/§6.1）。

- 内置角色保护：系统角色禁删（400）、``super_admin`` 禁停用/改权限/改数据范围/改父级（400）。
  ``RoleUpdate`` 无 ``code`` 字段，「系统角色改 code」由 DTO 结构天然不可达，
  服务层保留同文案兜底（路由/未来 DTO 扩展时仍受保护）。
- 防环：``validate_parent_change`` 沿新父链回溯，遇自身 → 400 ``Role hierarchy cycle detected``。
- 写操作 commit 后调用 ``bump_rbac_epoch``（``cache`` 可选注入）。
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from logging import getLogger
from uuid import UUID, uuid4

from app.cache.permission_cache import PermissionCache
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    RuleViolationError,
)
from app.domain.data_scope import DataScope
from app.domain.entities import RoleEntity, UserEntity
from app.domain.permissions_catalog import CODE_PATTERN
from app.domain.rbac_policy import (
    collect_effective_permission_ids,
    validate_parent_change,
)
from app.repositories.ports import UnitOfWork
from app.schemas.role import RoleCreate, RoleUpdate

logger = getLogger(__name__)

SUPER_ADMIN_CODE = "super_admin"


@dataclass(frozen=True)
class RoleDetailData:
    """`GET/POST /roles` 聚合返回（路由层转 `RoleDetail`）。"""

    role: RoleEntity
    permission_ids: list[UUID]
    department_ids: list[UUID]
    effective_permission_ids: list[UUID]


def _get_role_or_404(uow: UnitOfWork, role_id: UUID) -> RoleEntity:
    role = uow.roles.get(role_id)
    if role is None:
        raise NotFoundError("Role not found")
    return role


def _validate_permission_ids(uow: UnitOfWork, permission_ids: list[UUID]) -> list[UUID]:
    """去重（保序）并校验权限 id 存在；不存在 → 400 ``Permission not found: <id>``。"""
    unique_ids: list[UUID] = []
    seen: set[UUID] = set()
    for pid in permission_ids:
        if pid in seen:
            continue
        seen.add(pid)
        if uow.permissions.get(pid) is None:
            raise RuleViolationError(f"Permission not found: {pid}")
        unique_ids.append(pid)
    return unique_ids


def _validate_department_ids(uow: UnitOfWork, department_ids: list[UUID]) -> list[UUID]:
    """去重（保序）并校验部门 id 存在；不存在 → 400 ``Department not found: <id>``。"""
    unique_ids: list[UUID] = []
    seen: set[UUID] = set()
    for did in department_ids:
        if did in seen:
            continue
        seen.add(did)
        if uow.departments.get(did) is None:
            raise RuleViolationError(f"Department not found: {did}")
        unique_ids.append(did)
    return unique_ids


def _validate_data_scope(value: str) -> None:
    """校验 data_scope 为合法枚举；非法 → 400 ``Invalid data scope``。"""
    try:
        DataScope(value)
    except ValueError:
        raise RuleViolationError("Invalid data scope") from None


def list_roles(
    uow: UnitOfWork, *, skip: int, limit: int, q: str | None = None
) -> tuple[list[RoleEntity], int]:
    """分页查询角色（q 匹配 code/name）。"""
    return uow.roles.list(skip=skip, limit=limit, q=q)


def create_role(
    uow: UnitOfWork, dto: RoleCreate, *, cache: PermissionCache | None = None
) -> RoleEntity:
    """创建角色；code 需匹配权限码正则（§5.5）；重复 code → 409；父级防环；权限/部门 id 校验。"""
    if not CODE_PATTERN.match(dto.code):
        raise RuleViolationError("Invalid role code")
    if uow.roles.get_by_code(dto.code) is not None:
        raise ConflictError("Role code already exists")
    _validate_data_scope(dto.data_scope)
    if dto.parent_id is not None and uow.roles.get(dto.parent_id) is None:
        raise NotFoundError("Parent role not found")
    role = RoleEntity(
        id=uuid4(),
        code=dto.code,
        name=dto.name,
        description=dto.description,
        data_scope=dto.data_scope,
        parent_id=dto.parent_id,
        created_at=datetime.now(UTC),
    )
    role = uow.roles.add(role)
    if dto.parent_id is not None and not validate_parent_change(
        role.id, dto.parent_id, uow.roles.get
    ):
        raise RuleViolationError("Role hierarchy cycle detected")
    if dto.permission_ids is not None:
        uow.roles.set_permissions(
            role.id, _validate_permission_ids(uow, dto.permission_ids)
        )
    if dto.department_ids is not None:
        uow.roles.set_departments(
            role.id, _validate_department_ids(uow, dto.department_ids)
        )
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return role


def get_role_detail(uow: UnitOfWork, role_id: UUID) -> RoleDetailData:
    """角色详情：直接权限/部门 + 父链闭包有效权限 id。"""
    role = _get_role_or_404(uow, role_id)
    effective = collect_effective_permission_ids(
        role.id, uow.roles.get, uow.roles.get_permission_ids
    )
    return RoleDetailData(
        role=role,
        permission_ids=uow.roles.get_permission_ids(role.id),
        department_ids=uow.roles.get_department_ids(role.id),
        effective_permission_ids=sorted(effective),
    )


def update_role(
    uow: UnitOfWork,
    role_id: UUID,
    dto: RoleUpdate,
    *,
    cache: PermissionCache | None = None,
    actor: UserEntity | None = None,
) -> RoleEntity:
    """更新角色；``super_admin`` 敏感字段（数据范围/父级/停用）→ 400；防环。

    ``actor`` 非 superuser 时，对 ``super_admin`` 的任何修改（含展示字段）→ 400
    （AC-RBAC-08：admin 不得触碰 super_admin 角色）。
    """
    role = _get_role_or_404(uow, role_id)
    fields = dto.model_dump(exclude_unset=True)
    if role.is_system and "code" in fields:
        raise RuleViolationError("System role code cannot be modified")
    if role.code == SUPER_ADMIN_CODE and actor is not None and not actor.is_superuser:
        raise RuleViolationError("Super admin role cannot be modified")
    if role.code == SUPER_ADMIN_CODE and (
        "data_scope" in fields or "parent_id" in fields or "is_active" in fields
    ):
        raise RuleViolationError("Super admin role cannot be modified")
    if dto.data_scope is not None:
        _validate_data_scope(dto.data_scope)
    if dto.parent_id is not None and dto.parent_id != role.parent_id:
        if uow.roles.get(dto.parent_id) is None:
            raise NotFoundError("Parent role not found")
        if not validate_parent_change(role.id, dto.parent_id, uow.roles.get):
            raise RuleViolationError("Role hierarchy cycle detected")
    updated = replace(role, **fields)
    uow.roles.save(updated)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return updated


def delete_role(
    uow: UnitOfWork, role_id: UUID, *, cache: PermissionCache | None = None
) -> None:
    """删除角色；系统角色 → 400。显式清空权限/部门关联（user_role 由 FK CASCADE 处理）。"""
    role = _get_role_or_404(uow, role_id)
    if role.is_system:
        raise RuleViolationError("System roles cannot be deleted")
    uow.roles.set_permissions(role.id, [])
    uow.roles.set_departments(role.id, [])
    uow.roles.delete(role.id)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()


def set_role_permissions(
    uow: UnitOfWork,
    role_id: UUID,
    permission_ids: list[UUID],
    *,
    cache: PermissionCache | None = None,
) -> None:
    """全量替换角色权限；``super_admin`` → 400；未知权限 id → 400。"""
    role = _get_role_or_404(uow, role_id)
    if role.code == SUPER_ADMIN_CODE:
        raise RuleViolationError("Super admin permissions cannot be modified")
    uow.roles.set_permissions(role.id, _validate_permission_ids(uow, permission_ids))
    uow.commit()
    if cache is not None:
        cache.bump_epoch()


def set_role_data_scope(
    uow: UnitOfWork,
    role_id: UUID,
    data_scope: str,
    department_ids: list[UUID],
    *,
    cache: PermissionCache | None = None,
) -> RoleEntity:
    """全量替换角色数据范围；非 CUSTOM 强制清空 ``role_department``。"""
    role = _get_role_or_404(uow, role_id)
    if role.code == SUPER_ADMIN_CODE:
        raise RuleViolationError("Super admin data scope cannot be modified")
    _validate_data_scope(data_scope)
    updated = replace(role, data_scope=data_scope)
    if data_scope == DataScope.CUSTOM.value:
        uow.roles.set_departments(
            role.id, _validate_department_ids(uow, department_ids)
        )
    else:
        uow.roles.set_departments(role.id, [])
    uow.roles.save(updated)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return updated
