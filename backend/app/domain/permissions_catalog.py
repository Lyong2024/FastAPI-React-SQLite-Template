"""系统权限目录（单一事实源）与权限码规范（规划文档 §4.3、§5.5、§15.2）。"""

import re
from dataclasses import dataclass
from enum import StrEnum

# 权限码 / 部门 code 校验正则（§5.5）
CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*(:[a-z][a-z0-9_-]*)*(:[a-z][a-z0-9_-]*)?$")
DEPARTMENT_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,64}$")

# 通配符：仅代表超级管理员旁路，不入库、不授予任何角色记录
WILDCARD = "*"


class PermissionType(StrEnum):
    """权限节点类型。"""

    DIRECTORY = "directory"
    MENU = "menu"
    BUTTON = "button"


class P:
    """系统权限码常量（27 个，§15.2 速查表）。"""

    DIR_SYSTEM: str = "dir:system"

    MENU_ROLE: str = "menu:role"
    ROLE_READ: str = "role:read"
    ROLE_CREATE: str = "role:create"
    ROLE_UPDATE: str = "role:update"
    ROLE_DELETE: str = "role:delete"
    ROLE_ASSIGN_PERMISSION: str = "role:assign-permission"

    MENU_PERMISSION: str = "menu:permission"
    PERMISSION_READ: str = "permission:read"
    PERMISSION_CREATE: str = "permission:create"
    PERMISSION_UPDATE: str = "permission:update"
    PERMISSION_DELETE: str = "permission:delete"

    MENU_DEPARTMENT: str = "menu:department"
    DEPARTMENT_READ: str = "department:read"
    DEPARTMENT_CREATE: str = "department:create"
    DEPARTMENT_UPDATE: str = "department:update"
    DEPARTMENT_DELETE: str = "department:delete"

    MENU_USER_GRANT: str = "menu:user-grant"
    USER_READ: str = "user:read"
    USER_CREATE: str = "user:create"
    USER_UPDATE: str = "user:update"
    USER_DELETE: str = "user:delete"
    USER_ASSIGN_ROLE: str = "user:assign-role"

    ITEM_READ: str = "item:read"
    ITEM_CREATE: str = "item:create"
    ITEM_UPDATE: str = "item:update"
    ITEM_DELETE: str = "item:delete"


@dataclass(frozen=True)
class PermissionSpec:
    """系统权限目录条目（展示字段即默认值，seed 同步时使用）。"""

    code: str
    name: str
    type: PermissionType
    parent_code: str | None
    sort_order: int
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    description: str | None = None


# 系统权限目录：恰好 27 条（1 目录 + 4 菜单 + 22 按钮），按「父先子后」拓扑序，
# sort_order 100..203 严格递增，逐条对应 §4.3 表。
SYSTEM_PERMISSIONS: tuple[PermissionSpec, ...] = (
    PermissionSpec(
        code=P.DIR_SYSTEM,
        name="系统管理",
        type=PermissionType.DIRECTORY,
        parent_code=None,
        sort_order=100,
        icon="Settings",
    ),
    PermissionSpec(
        code=P.MENU_ROLE,
        name="角色管理",
        type=PermissionType.MENU,
        parent_code=P.DIR_SYSTEM,
        sort_order=110,
        path="/rbac/roles",
        component="rbac/roles",
        icon="ShieldCheck",
    ),
    PermissionSpec(
        code=P.ROLE_READ,
        name="查看角色",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_ROLE,
        sort_order=111,
    ),
    PermissionSpec(
        code=P.ROLE_CREATE,
        name="新建角色",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_ROLE,
        sort_order=112,
    ),
    PermissionSpec(
        code=P.ROLE_UPDATE,
        name="编辑角色（含数据范围）",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_ROLE,
        sort_order=113,
    ),
    PermissionSpec(
        code=P.ROLE_DELETE,
        name="删除角色",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_ROLE,
        sort_order=114,
    ),
    PermissionSpec(
        code=P.ROLE_ASSIGN_PERMISSION,
        name="分配权限",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_ROLE,
        sort_order=115,
    ),
    PermissionSpec(
        code=P.MENU_PERMISSION,
        name="权限管理",
        type=PermissionType.MENU,
        parent_code=P.DIR_SYSTEM,
        sort_order=120,
        path="/rbac/permissions",
        component="rbac/permissions",
        icon="KeyRound",
    ),
    PermissionSpec(
        code=P.PERMISSION_READ,
        name="查看权限",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_PERMISSION,
        sort_order=121,
    ),
    PermissionSpec(
        code=P.PERMISSION_CREATE,
        name="新建权限",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_PERMISSION,
        sort_order=122,
    ),
    PermissionSpec(
        code=P.PERMISSION_UPDATE,
        name="编辑权限",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_PERMISSION,
        sort_order=123,
    ),
    PermissionSpec(
        code=P.PERMISSION_DELETE,
        name="删除权限",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_PERMISSION,
        sort_order=124,
    ),
    PermissionSpec(
        code=P.MENU_DEPARTMENT,
        name="部门管理",
        type=PermissionType.MENU,
        parent_code=P.DIR_SYSTEM,
        sort_order=130,
        path="/rbac/departments",
        component="rbac/departments",
        icon="Network",
    ),
    PermissionSpec(
        code=P.DEPARTMENT_READ,
        name="查看部门",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_DEPARTMENT,
        sort_order=131,
    ),
    PermissionSpec(
        code=P.DEPARTMENT_CREATE,
        name="新建部门",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_DEPARTMENT,
        sort_order=132,
    ),
    PermissionSpec(
        code=P.DEPARTMENT_UPDATE,
        name="编辑部门",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_DEPARTMENT,
        sort_order=133,
    ),
    PermissionSpec(
        code=P.DEPARTMENT_DELETE,
        name="删除部门",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_DEPARTMENT,
        sort_order=134,
    ),
    PermissionSpec(
        code=P.MENU_USER_GRANT,
        name="用户授权",
        type=PermissionType.MENU,
        parent_code=P.DIR_SYSTEM,
        sort_order=140,
        path="/rbac/user-roles",
        component="rbac/user-roles",
        icon="UserCog",
    ),
    PermissionSpec(
        code=P.USER_READ,
        name="查看用户",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_USER_GRANT,
        sort_order=141,
    ),
    PermissionSpec(
        code=P.USER_CREATE,
        name="新建用户",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_USER_GRANT,
        sort_order=142,
    ),
    PermissionSpec(
        code=P.USER_UPDATE,
        name="编辑用户",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_USER_GRANT,
        sort_order=143,
    ),
    PermissionSpec(
        code=P.USER_DELETE,
        name="删除用户",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_USER_GRANT,
        sort_order=144,
    ),
    PermissionSpec(
        code=P.USER_ASSIGN_ROLE,
        name="分配角色",
        type=PermissionType.BUTTON,
        parent_code=P.MENU_USER_GRANT,
        sort_order=145,
    ),
    # item:* 无菜单节点（保留静态侧边栏），parent 为空
    PermissionSpec(
        code=P.ITEM_READ,
        name="查看条目",
        type=PermissionType.BUTTON,
        parent_code=None,
        sort_order=200,
    ),
    PermissionSpec(
        code=P.ITEM_CREATE,
        name="新建条目",
        type=PermissionType.BUTTON,
        parent_code=None,
        sort_order=201,
    ),
    PermissionSpec(
        code=P.ITEM_UPDATE,
        name="编辑条目",
        type=PermissionType.BUTTON,
        parent_code=None,
        sort_order=202,
    ),
    PermissionSpec(
        code=P.ITEM_DELETE,
        name="删除条目",
        type=PermissionType.BUTTON,
        parent_code=None,
        sort_order=203,
    ),
)
