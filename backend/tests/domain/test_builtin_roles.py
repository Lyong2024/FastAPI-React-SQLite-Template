"""内置角色矩阵测试（§4.4 逐项核对，AC-RBAC-01 领域部分）。"""

from app.domain.builtin_roles import (
    BUILTIN_ROLES,
    DEFAULT_USER_ROLE_CODE,
    SYSTEM_ROLE_CODES,
    BuiltinRoleSpec,
)
from app.domain.permissions_catalog import SYSTEM_PERMISSIONS, P

_CATALOG_CODES = frozenset(spec.code for spec in SYSTEM_PERMISSIONS)
_ROLES_BY_CODE = {role.code: role for role in BUILTIN_ROLES}


def test_three_builtin_roles() -> None:
    assert len(BUILTIN_ROLES) == 3
    assert all(isinstance(role, BuiltinRoleSpec) for role in BUILTIN_ROLES)
    assert set(_ROLES_BY_CODE) == {"super_admin", "admin", "user"}
    assert SYSTEM_ROLE_CODES == frozenset({"super_admin", "admin", "user"})
    assert DEFAULT_USER_ROLE_CODE == "user"
    assert DEFAULT_USER_ROLE_CODE in _ROLES_BY_CODE


def test_all_roles_are_system_and_root_level() -> None:
    for role in BUILTIN_ROLES:
        assert role.is_system
        assert role.parent_code is None


def test_super_admin_has_all_system_permissions_and_all_scope() -> None:
    role = _ROLES_BY_CODE["super_admin"]
    assert role.data_scope == "ALL"
    assert role.permission_codes == _CATALOG_CODES
    assert len(role.permission_codes) == 27


def test_admin_matrix_exact() -> None:
    admin = _ROLES_BY_CODE["admin"]
    assert admin.data_scope == "DEPT_AND_BELOW"
    assert admin.permission_codes == frozenset(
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
    assert len(admin.permission_codes) == 24


def test_admin_negative_assertions() -> None:
    admin = _ROLES_BY_CODE["admin"]
    # 不能维护权限目录
    assert P.PERMISSION_CREATE not in admin.permission_codes
    assert P.PERMISSION_UPDATE not in admin.permission_codes
    assert P.PERMISSION_DELETE not in admin.permission_codes


def test_user_role_only_item_codes() -> None:
    user = _ROLES_BY_CODE["user"]
    assert user.data_scope == "SELF"
    assert user.permission_codes == frozenset(
        {P.ITEM_READ, P.ITEM_CREATE, P.ITEM_UPDATE, P.ITEM_DELETE}
    )
    assert len(user.permission_codes) == 4


def test_permission_codes_are_valid_catalog_codes() -> None:
    for role in BUILTIN_ROLES:
        assert role.permission_codes <= _CATALOG_CODES, role.code
