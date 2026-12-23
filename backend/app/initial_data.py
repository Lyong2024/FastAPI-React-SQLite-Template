"""初始数据种子（规划文档 §4.7 幂等同步）。

同步顺序：① 系统权限目录（27 码，按 code 对齐）→ ② 内置角色（缺失创建；
super_admin 每次运行强制校正）→ ③ FIRST_SUPERUSER 创建 + super_admin
角色绑定 → ④ commit → ⑤ logging 摘要。

入口：`python app/initial_data.py`（prestart.sh 调用，内部
`build_runtime(settings)`）；测试可注入既有 UnitOfWork：
`init_db(uow)`（同步 + 提交）。全程 logging，无 print。
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, replace
from uuid import UUID

from app.core.config import settings
from app.core.security import get_password_hash
from app.domain.builtin_roles import BUILTIN_ROLES
from app.domain.entities import PermissionEntity, RoleEntity, UserEntity
from app.domain.permissions_catalog import SYSTEM_PERMISSIONS
from app.repositories.ports import UnitOfWork

logger = logging.getLogger(__name__)

# super_admin 角色 code（强制校正与 FIRST_SUPERUSER 绑定的锚点）
SUPER_ADMIN_ROLE_CODE = "super_admin"


@dataclass(frozen=True)
class SeedReport:
    """种子执行摘要（logging 与测试断言用）。"""

    permissions_created: int = 0
    permissions_struct_fixed: int = 0
    permissions_unknown_system: int = 0
    roles_created: int = 0
    roles_force_fixed: int = 0
    user_created: bool = False
    user_role_bound: bool = False


def _sync_permissions(uow: UnitOfWork) -> tuple[int, int, int]:
    """① 目录同步：缺失新建；已存在系统权限仅校正结构字段；目录外系统权限告警不删除。

    SYSTEM_PERMISSIONS 为「父先子后」拓扑序，单趟即可解析 parent。
    """
    created = 0
    fixed = 0
    existing: dict[str, PermissionEntity] = {
        perm.code: perm for perm in uow.permissions.list()
    }
    catalog_codes = {spec.code for spec in SYSTEM_PERMISSIONS}
    for spec in SYSTEM_PERMISSIONS:
        perm = existing.get(spec.code)
        parent_id = (
            existing[spec.parent_code].id if spec.parent_code is not None else None
        )
        if perm is None:
            new_perm = uow.permissions.add(
                PermissionEntity(
                    id=uuid.uuid4(),
                    code=spec.code,
                    name=spec.name,
                    type=str(spec.type),
                    parent_id=parent_id,
                    sort_order=spec.sort_order,
                    path=spec.path,
                    component=spec.component,
                    icon=spec.icon,
                    description=spec.description,
                    is_system=True,
                )
            )
            existing[spec.code] = new_perm
            created += 1
        elif perm.is_system:
            # 仅校正结构字段（type/parent_id）；展示字段（name/icon/path/
            # component/sort_order/is_visible）不覆盖管理员自定义值
            if perm.type != str(spec.type) or perm.parent_id != parent_id:
                uow.permissions.save(
                    replace(perm, type=str(spec.type), parent_id=parent_id)
                )
                fixed += 1
    unknown = sorted(
        code
        for code, perm in existing.items()
        if perm.is_system and code not in catalog_codes
    )
    for code in unknown:
        logger.warning("系统权限不在目录中: %s（保留，不删除）", code)
    return created, fixed, len(unknown)


def _sync_roles(
    uow: UnitOfWork, permission_ids_by_code: dict[str, UUID]
) -> tuple[int, int]:
    """② 内置角色：缺失创建并授予默认矩阵；super_admin 每次运行强制校正。

    admin/user 已存在时不改动（权限只在首次创建时写入）。
    """
    created = 0
    fixed = 0
    for spec in BUILTIN_ROLES:
        role = uow.roles.get_by_code(spec.code)
        if role is None:
            perm_ids = [
                permission_ids_by_code[code] for code in sorted(spec.permission_codes)
            ]
            new_role = uow.roles.add(
                RoleEntity(
                    id=uuid.uuid4(),
                    code=spec.code,
                    name=spec.name,
                    description=spec.description,
                    data_scope=spec.data_scope,
                    parent_id=None,
                    is_system=True,
                )
            )
            uow.roles.set_permissions(new_role.id, perm_ids)
            created += 1
        elif spec.code == SUPER_ADMIN_ROLE_CODE:
            desired_ids = sorted(permission_ids_by_code.values())
            current_ids = set(uow.roles.get_permission_ids(role.id))
            need_fix_scope = role.data_scope != "ALL" or not role.is_active
            need_fix_perms = current_ids != set(desired_ids)
            if need_fix_scope:
                uow.roles.save(replace(role, data_scope="ALL", is_active=True))
            if need_fix_perms:
                uow.roles.set_permissions(role.id, desired_ids)
            if need_fix_scope or need_fix_perms:
                fixed += 1
    return created, fixed


def _ensure_first_superuser(uow: UnitOfWork) -> tuple[bool, bool]:
    """③ FIRST_SUPERUSER：email 不存在则创建；确保绑定 super_admin 角色。"""
    user = uow.users.get_by_email(settings.FIRST_SUPERUSER)
    created = False
    if user is None:
        user = uow.users.add(
            UserEntity(
                id=uuid.uuid4(),
                email=settings.FIRST_SUPERUSER,
                hashed_password=get_password_hash(settings.FIRST_SUPERUSER_PASSWORD),
                is_active=True,
                is_superuser=True,
                department_id=None,
            )
        )
        created = True
    role = uow.roles.get_by_code(SUPER_ADMIN_ROLE_CODE)
    if role is None:
        logger.warning(
            "内置角色 %s 缺失，无法为 %s 绑定",
            SUPER_ADMIN_ROLE_CODE,
            settings.FIRST_SUPERUSER,
        )
        return created, False
    role_ids = uow.users.get_role_ids(user.id)
    if role.id in role_ids:
        return created, False
    uow.users.set_roles(user.id, [*role_ids, role.id])
    return created, True


def seed(uow: UnitOfWork) -> SeedReport:
    """执行 §4.7 幂等同步（本函数不 commit；提交由调用方/init_db 负责）。"""
    perm_created, perm_fixed, perm_unknown = _sync_permissions(uow)
    permission_ids_by_code = {perm.code: perm.id for perm in uow.permissions.list()}
    roles_created, roles_fixed = _sync_roles(uow, permission_ids_by_code)
    user_created, user_bound = _ensure_first_superuser(uow)
    return SeedReport(
        permissions_created=perm_created,
        permissions_struct_fixed=perm_fixed,
        permissions_unknown_system=perm_unknown,
        roles_created=roles_created,
        roles_force_fixed=roles_fixed,
        user_created=user_created,
        user_role_bound=user_bound,
    )


def _seed_and_commit(uow: UnitOfWork) -> SeedReport:
    """同步 + 提交 + logging 摘要（§4.7 步骤 ④⑤）。"""
    report = seed(uow)
    uow.commit()
    logger.info(
        "种子完成：权限 新建=%s 结构校正=%s 目录外=%s；角色 新建=%s 强制校正=%s；"
        "超管 新建=%s 绑定=%s",
        report.permissions_created,
        report.permissions_struct_fixed,
        report.permissions_unknown_system,
        report.roles_created,
        report.roles_force_fixed,
        report.user_created,
        report.user_role_bound,
    )
    return report


def init_db(uow: UnitOfWork | None = None) -> SeedReport:
    """种子入口：注入 uow（测试）或自建 runtime（脚本运行）；同步后提交。"""
    if uow is None:
        from app.persistence.runtime import build_runtime

        runtime = build_runtime(settings)
        uow = runtime.create_uow()
        try:
            return _seed_and_commit(uow)
        finally:
            uow.close()
            runtime.dispose()
    return _seed_and_commit(uow)


def main() -> None:
    """脚本入口（prestart.sh：`python app/initial_data.py`）。"""
    logging.basicConfig(level=logging.INFO)
    logger.info("Creating initial data")
    init_db()
    logger.info("Initial data created")


if __name__ == "__main__":
    main()
