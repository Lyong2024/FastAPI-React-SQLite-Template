"""RBAC 策略纯函数测试：闭包/防环/菜单裁剪（AC-RBAC-06、AC-RBAC-12 领域部分）。"""

from collections.abc import Callable, Mapping, Sequence
from uuid import UUID, uuid4

from app.domain.entities import PermissionEntity, RoleEntity
from app.domain.rbac_policy import (
    MenuNode,
    build_menu_tree,
    collect_effective_permission_ids,
    role_has_permission,
    validate_parent_change,
)

# ---- 测试夹具 ----


def make_role(role_id: UUID, parent_id: UUID | None = None) -> RoleEntity:
    return RoleEntity(
        id=role_id, code=f"role-{role_id}", name="role", parent_id=parent_id
    )


def role_getter(
    roles: Mapping[UUID, RoleEntity],
) -> Callable[[UUID], RoleEntity | None]:
    return roles.get


def ids_getter(
    permissions: Mapping[UUID, Sequence[UUID]],
) -> Callable[[UUID], Sequence[UUID]]:
    def get(role_id: UUID) -> Sequence[UUID]:
        return permissions.get(role_id, ())

    return get


def make_perm(
    perm_id: UUID,
    code: str,
    perm_type: str,
    parent_id: UUID | None = None,
    sort_order: int = 0,
    is_visible: bool = True,
    path: str | None = None,
) -> PermissionEntity:
    return PermissionEntity(
        id=perm_id,
        code=code,
        name=code,
        type=perm_type,
        parent_id=parent_id,
        sort_order=sort_order,
        is_visible=is_visible,
        path=path,
    )


# ---- collect_effective_permission_ids ----


def test_collect_single_level_inherits_parent() -> None:
    parent, child = uuid4(), uuid4()
    pid_parent, pid_child = uuid4(), uuid4()
    roles = {parent: make_role(parent), child: make_role(child, parent_id=parent)}
    perms = {parent: [pid_parent], child: [pid_child]}
    result = collect_effective_permission_ids(
        child, role_getter(roles), ids_getter(perms)
    )
    assert result == frozenset({pid_parent, pid_child})


def test_collect_multi_level_chain() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    pa, pb, pc = uuid4(), uuid4(), uuid4()
    roles = {
        c: make_role(c),
        b: make_role(b, parent_id=c),
        a: make_role(a, parent_id=b),
    }
    perms = {c: [pc], b: [pb], a: [pa]}
    result = collect_effective_permission_ids(a, role_getter(roles), ids_getter(perms))
    assert result == frozenset({pa, pb, pc})


def test_collect_cycle_safe() -> None:
    a, b = uuid4(), uuid4()
    pa, pb = uuid4(), uuid4()
    roles = {a: make_role(a, parent_id=b), b: make_role(b, parent_id=a)}
    perms = {a: [pa], b: [pb]}
    result = collect_effective_permission_ids(a, role_getter(roles), ids_getter(perms))
    assert result == frozenset({pa, pb})


def test_collect_depth_limit() -> None:
    # 构造 40 级链：role[0].parent = role[1] ... role[39].parent = None
    roles: dict[UUID, RoleEntity] = {}
    perms: dict[UUID, Sequence[UUID]] = {}
    chain = [uuid4() for _ in range(40)]
    perm_ids = [uuid4() for _ in range(40)]
    for index, role_id in enumerate(chain):
        parent = chain[index + 1] if index + 1 < len(chain) else None
        roles[role_id] = make_role(role_id, parent_id=parent)
        perms[role_id] = [perm_ids[index]]
    result = collect_effective_permission_ids(
        chain[0], role_getter(roles), ids_getter(perms), max_depth=32
    )
    assert len(result) == 32
    assert set(result) == set(perm_ids[:32])
    short = collect_effective_permission_ids(
        chain[0], role_getter(roles), ids_getter(perms), max_depth=5
    )
    assert set(short) == set(perm_ids[:5])


def test_collect_missing_role_returns_empty() -> None:
    unknown = uuid4()
    result = collect_effective_permission_ids(unknown, role_getter({}), ids_getter({}))
    assert result == frozenset()


# ---- validate_parent_change ----


def test_validate_self_reference_rejected() -> None:
    a = uuid4()
    roles = {a: make_role(a)}
    assert not validate_parent_change(a, a, role_getter(roles))


def test_validate_cycle_rejected() -> None:
    a, b = uuid4(), uuid4()
    # a.parent = b；再把 b 的父改为 a → 成环
    roles = {a: make_role(a, parent_id=b), b: make_role(b)}
    assert not validate_parent_change(b, a, role_getter(roles))


def test_validate_existing_cycle_in_new_parent_chain_rejected() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    # a 与 b 已互成环（异常数据），把 c 挂到 a 下 → 拒绝
    roles = {
        a: make_role(a, parent_id=b),
        b: make_role(b, parent_id=a),
        c: make_role(c),
    }
    assert not validate_parent_change(c, a, role_getter(roles))


def test_validate_legal_change() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    roles = {a: make_role(a), b: make_role(b), c: make_role(c, parent_id=a)}
    # c 挂到无关的 b 下 → 合法
    assert validate_parent_change(c, b, role_getter(roles))
    # 改为顶层 → 合法
    assert validate_parent_change(c, None, role_getter(roles))


# ---- role_has_permission ----


def test_role_has_permission_includes_inherited() -> None:
    parent, child = uuid4(), uuid4()
    pid = uuid4()
    roles = {parent: make_role(parent), child: make_role(child, parent_id=parent)}
    perms = {parent: [pid], child: []}
    assert role_has_permission(
        child,
        "role:read",
        role_getter(roles),
        ids_getter(perms),
        lambda permission_id: "role:read" if permission_id == pid else None,
    )


# ---- build_menu_tree ----

_DIR = uuid4()
_MENU_ROLE = uuid4()
_MENU_PERM = uuid4()
_MENU_DEPT = uuid4()
_MENU_UG = uuid4()
_BTN_ROLE_READ = uuid4()


def menu_rows(is_visible_role_menu: bool = True) -> list[PermissionEntity]:
    return [
        make_perm(_DIR, "dir:system", "directory", sort_order=100),
        make_perm(
            _MENU_ROLE,
            "menu:role",
            "menu",
            parent_id=_DIR,
            sort_order=110,
            is_visible=is_visible_role_menu,
            path="/rbac/roles",
        ),
        make_perm(
            _BTN_ROLE_READ, "role:read", "button", parent_id=_MENU_ROLE, sort_order=111
        ),
        make_perm(
            _MENU_PERM, "menu:permission", "menu", parent_id=_DIR, sort_order=120
        ),
        make_perm(
            _MENU_DEPT, "menu:department", "menu", parent_id=_DIR, sort_order=130
        ),
        make_perm(_MENU_UG, "menu:user-grant", "menu", parent_id=_DIR, sort_order=140),
    ]


def test_superuser_gets_full_tree() -> None:
    tree = build_menu_tree(menu_rows(), frozenset(), is_superuser=True)
    assert len(tree) == 1
    root = tree[0]
    assert root.code == "dir:system"
    assert [child.code for child in root.children] == [
        "menu:role",
        "menu:permission",
        "menu:department",
        "menu:user-grant",
    ]
    # button 不参与菜单
    assert all(child.code != "role:read" for child in root.children)


def test_full_admin_gets_full_tree() -> None:
    held = frozenset(
        {
            "dir:system",
            "menu:role",
            "role:read",
            "menu:permission",
            "menu:department",
            "menu:user-grant",
        }
    )
    tree = build_menu_tree(menu_rows(), held)
    assert tree == build_menu_tree(menu_rows(), frozenset(), is_superuser=True)


def test_only_role_read_prunes_to_role_menu() -> None:
    tree = build_menu_tree(menu_rows(), frozenset({"role:read"}))
    assert len(tree) == 1
    root = tree[0]
    assert root.code == "dir:system"
    assert [child.code for child in root.children] == ["menu:role"]
    assert root.children[0].children == ()


def test_holding_menu_code_only_shows_menu() -> None:
    tree = build_menu_tree(menu_rows(), frozenset({"menu:role"}))
    assert [child.code for child in tree[0].children] == ["menu:role"]


def test_invisible_menu_hidden_but_dir_pruned() -> None:
    # menu:role 不可见：即使持码也不返回；dir:system 无可见子节点 → 整体为空
    tree = build_menu_tree(
        menu_rows(is_visible_role_menu=False), frozenset({"role:read", "menu:role"})
    )
    assert tree == []


def test_dir_code_held_without_menu_codes() -> None:
    tree = build_menu_tree(menu_rows(), frozenset({"dir:system"}))
    assert len(tree) == 1
    assert tree[0].code == "dir:system"
    assert tree[0].children == ()


def test_no_permissions_empty_tree() -> None:
    assert build_menu_tree(menu_rows(), frozenset()) == []
    assert build_menu_tree([], frozenset()) == []


def test_menu_node_fields() -> None:
    tree = build_menu_tree(menu_rows(), frozenset(), is_superuser=True)
    role_menu = tree[0].children[0]
    assert isinstance(role_menu, MenuNode)
    assert role_menu.name == "menu:role"
    assert role_menu.path == "/rbac/roles"
    assert role_menu.sort_order == 110
