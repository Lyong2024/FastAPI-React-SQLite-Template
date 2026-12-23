"""内置角色与授权矩阵（规划文档 §4.4；seed 使用）。"""

from dataclasses import dataclass

from app.domain.permissions_catalog import SYSTEM_PERMISSIONS, P


@dataclass(frozen=True)
class BuiltinRoleSpec:
    """内置角色规格（seed 缺失时创建并授予默认矩阵）。"""

    code: str
    name: str
    description: str
    data_scope: str
    parent_code: str | None
    permission_codes: frozenset[str]
    is_system: bool = True
    sort_order: int = 0


# super_admin：全部系统权限（目录/菜单/按钮全量，27 条）
_SUPER_ADMIN_PERMISSIONS: frozenset[str] = frozenset(
    spec.code for spec in SYSTEM_PERMISSIONS
)

# admin：§4.4 精确矩阵（24 码；不含 permission:create/update/delete）
_ADMIN_PERMISSIONS: frozenset[str] = frozenset(
    {
        P.DIR_SYSTEM,
        P.MENU_ROLE,
        P.MENU_PERMISSION,
        P.MENU_DEPARTMENT,
        P.MENU_USER_GRANT,
        P.ROLE_READ,
        P.ROLE_CREATE,
        P.ROLE_UPDATE,
        P.ROLE_DELETE,
        P.ROLE_ASSIGN_PERMISSION,
        P.PERMISSION_READ,
        P.DEPARTMENT_READ,
        P.DEPARTMENT_CREATE,
        P.DEPARTMENT_UPDATE,
        P.DEPARTMENT_DELETE,
        P.USER_READ,
        P.USER_CREATE,
        P.USER_UPDATE,
        P.USER_DELETE,
        P.USER_ASSIGN_ROLE,
        P.ITEM_READ,
        P.ITEM_CREATE,
        P.ITEM_UPDATE,
        P.ITEM_DELETE,
    }
)

# user：仅 item 四码
_USER_PERMISSIONS: frozenset[str] = frozenset(
    {P.ITEM_READ, P.ITEM_CREATE, P.ITEM_UPDATE, P.ITEM_DELETE}
)


BUILTIN_ROLES: tuple[BuiltinRoleSpec, ...] = (
    BuiltinRoleSpec(
        code="super_admin",
        name="超级管理员",
        description="全部系统权限与全部数据；不可删/不可停用/不可改 code",
        data_scope="ALL",
        parent_code=None,
        permission_codes=_SUPER_ADMIN_PERMISSIONS,
        sort_order=0,
    ),
    BuiltinRoleSpec(
        code="admin",
        name="管理员",
        description="日常管理角色；不能维护权限目录、不能操作超管",
        data_scope="DEPT_AND_BELOW",
        parent_code=None,
        permission_codes=_ADMIN_PERMISSIONS,
        sort_order=1,
    ),
    BuiltinRoleSpec(
        code="user",
        name="普通用户",
        description="新用户默认角色；仅本人条目数据",
        data_scope="SELF",
        parent_code=None,
        permission_codes=_USER_PERMISSIONS,
        sort_order=2,
    ),
)

# 新用户默认角色（D-07）
DEFAULT_USER_ROLE_CODE: str = "user"

# 内置角色 code 集合（服务层保护规则使用）
SYSTEM_ROLE_CODES: frozenset[str] = frozenset(role.code for role in BUILTIN_ROLES)
