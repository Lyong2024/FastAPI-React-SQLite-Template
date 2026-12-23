"""系统权限目录测试：计数、拓扑序、正则、P 常量一致性（AC-RBAC-01 领域部分）。"""

from app.domain.permissions_catalog import (
    CODE_PATTERN,
    DEPARTMENT_CODE_PATTERN,
    SYSTEM_PERMISSIONS,
    WILDCARD,
    P,
    PermissionSpec,
    PermissionType,
)


def test_catalog_has_exactly_27_specs() -> None:
    assert len(SYSTEM_PERMISSIONS) == 27
    assert all(isinstance(spec, PermissionSpec) for spec in SYSTEM_PERMISSIONS)


def test_type_breakdown_matches_doc() -> None:
    types = [spec.type for spec in SYSTEM_PERMISSIONS]
    assert types.count(PermissionType.DIRECTORY) == 1
    assert types.count(PermissionType.MENU) == 4
    assert types.count(PermissionType.BUTTON) == 22


def test_codes_unique_and_match_pattern() -> None:
    codes = [spec.code for spec in SYSTEM_PERMISSIONS]
    assert len(set(codes)) == 27
    for code in codes:
        assert CODE_PATTERN.match(code), code
        assert code != WILDCARD


def test_topological_order_parent_before_child() -> None:
    code_to_index = {spec.code: index for index, spec in enumerate(SYSTEM_PERMISSIONS)}
    for spec in SYSTEM_PERMISSIONS:
        if spec.parent_code is None:
            continue
        assert spec.parent_code in code_to_index, spec.code
        assert code_to_index[spec.parent_code] < code_to_index[spec.code], spec.code


def test_sort_order_strictly_increasing() -> None:
    sort_orders = [spec.sort_order for spec in SYSTEM_PERMISSIONS]
    assert sort_orders == sorted(sort_orders)
    assert len(set(sort_orders)) == 27
    assert sort_orders[0] == 100
    assert sort_orders[-1] == 203


def test_p_constants_cover_catalog_exactly() -> None:
    p_codes = frozenset(
        value
        for name, value in vars(P).items()
        if isinstance(value, str) and not name.startswith("_")
    )
    catalog_codes = frozenset(spec.code for spec in SYSTEM_PERMISSIONS)
    assert p_codes == catalog_codes
    assert len(p_codes) == 27


def test_root_and_item_permissions_have_no_parent() -> None:
    roots = {spec.code for spec in SYSTEM_PERMISSIONS if spec.parent_code is None}
    assert roots == {
        P.DIR_SYSTEM,
        P.ITEM_READ,
        P.ITEM_CREATE,
        P.ITEM_UPDATE,
        P.ITEM_DELETE,
    }


def test_menu_display_fields_match_doc_table() -> None:
    by_code = {spec.code: spec for spec in SYSTEM_PERMISSIONS}
    menu_role = by_code[P.MENU_ROLE]
    assert menu_role.name == "角色管理"
    assert menu_role.path == "/rbac/roles"
    assert menu_role.component == "rbac/roles"
    assert menu_role.icon == "ShieldCheck"
    assert menu_role.sort_order == 110
    assert by_code[P.DIR_SYSTEM].icon == "Settings"
    assert by_code[P.MENU_PERMISSION].component == "rbac/permissions"
    assert by_code[P.MENU_DEPARTMENT].component == "rbac/departments"
    assert by_code[P.MENU_USER_GRANT].component == "rbac/user-roles"


def test_department_code_pattern() -> None:
    assert DEPARTMENT_CODE_PATTERN.match("RD-Team_01")
    assert DEPARTMENT_CODE_PATTERN.match("ab")
    assert not DEPARTMENT_CODE_PATTERN.match("a")  # 长度 < 2
    assert not DEPARTMENT_CODE_PATTERN.match("含中文")
    assert not DEPARTMENT_CODE_PATTERN.match("x" * 65)


def test_code_pattern_rejects_invalid() -> None:
    assert CODE_PATTERN.match("role:read")
    assert CODE_PATTERN.match("dir:system")
    assert CODE_PATTERN.match("user:assign-role")
    assert not CODE_PATTERN.match("Role:read")  # 大写
    assert not CODE_PATTERN.match("role:")  # 尾随冒号
    assert not CODE_PATTERN.match(":role")  # 前导冒号
    assert not CODE_PATTERN.match("role read")  # 空格
