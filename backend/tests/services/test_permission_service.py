"""permission_service 单测：code 校验、层级规则、系统保护、树。"""

from uuid import UUID, uuid4

import pytest

from app.core.exceptions import ConflictError, NotFoundError, RuleViolationError
from app.domain.permissions_catalog import P
from app.schemas.permission import PermissionCreate, PermissionUpdate
from app.services import permission_service
from tests.services.conftest import FakeUnitOfWork


def _find_id(uow: FakeUnitOfWork, code: str) -> UUID:
    permission = uow.permissions.get_by_code(code)
    assert permission is not None
    return permission.id


def test_create_permission_invalid_code(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.create_permission(
            seeded_uow, PermissionCreate(code="BAD CODE!", name="X", type="button")
        )
    assert str(exc_info.value) == "Invalid permission code"


def test_create_permission_duplicate_code(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(ConflictError) as exc_info:
        permission_service.create_permission(
            seeded_uow, PermissionCreate(code=P.ITEM_READ, name="X", type="button")
        )
    assert str(exc_info.value) == "Permission code already exists"


def test_create_permission_invalid_type(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.create_permission(
            seeded_uow, PermissionCreate(code="ok:code", name="X", type="widget")
        )
    assert str(exc_info.value) == "Invalid permission type"


def test_create_permission_valid_hierarchy(seeded_uow: FakeUnitOfWork) -> None:
    menu_id = _find_id(seeded_uow, P.MENU_ROLE)
    permission = permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="role:export", name="Export", type="button", parent_id=menu_id
        ),
    )
    assert permission.is_system is False
    assert permission.parent_id == menu_id


def test_create_permission_button_under_directory_rejected(
    seeded_uow: FakeUnitOfWork,
) -> None:
    dir_id = _find_id(seeded_uow, P.DIR_SYSTEM)
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.create_permission(
            seeded_uow,
            PermissionCreate(code="x:y", name="X", type="button", parent_id=dir_id),
        )
    assert str(exc_info.value) == "Invalid permission hierarchy"


def test_create_permission_menu_under_menu_ok(
    seeded_uow: FakeUnitOfWork,
) -> None:
    # MENU 父允许子为 {DIRECTORY, MENU, BUTTON}，menu under menu 是合法的
    menu_id = _find_id(seeded_uow, P.MENU_ROLE)
    permission = permission_service.create_permission(
        seeded_uow,
        PermissionCreate(code="x:sub", name="Sub", type="menu", parent_id=menu_id),
    )
    assert permission.parent_id == menu_id


def test_create_permission_unknown_parent(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.create_permission(
            seeded_uow,
            PermissionCreate(code="x:y", name="X", type="menu", parent_id=uuid4()),
        )
    assert str(exc_info.value) == "Parent permission not found"


def test_update_system_permission_structure_rejected(
    seeded_uow: FakeUnitOfWork,
) -> None:
    item_read_id = _find_id(seeded_uow, P.ITEM_READ)
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.update_permission(
            seeded_uow, item_read_id, PermissionUpdate(code="item:read2")
        )
    assert str(exc_info.value) == "System permission structure cannot be modified"


def test_update_custom_permission_allowed(seeded_uow: FakeUnitOfWork) -> None:
    menu_id = _find_id(seeded_uow, P.MENU_ROLE)
    permission = permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="role:export", name="Export", type="button", parent_id=menu_id
        ),
    )
    updated = permission_service.update_permission(
        seeded_uow, permission.id, PermissionUpdate(name="Exporter", is_visible=False)
    )
    assert updated.name == "Exporter"
    assert updated.is_visible is False


def test_update_permission_reparent_cycle_rejected(
    seeded_uow: FakeUnitOfWork,
) -> None:
    menu_id = _find_id(seeded_uow, P.MENU_ROLE)
    a = permission_service.create_permission(
        seeded_uow,
        PermissionCreate(code="a:b", name="A", type="menu", parent_id=menu_id),
    )
    b = permission_service.create_permission(
        seeded_uow, PermissionCreate(code="a:c", name="B", type="menu", parent_id=a.id)
    )
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.update_permission(
            seeded_uow, a.id, PermissionUpdate(parent_id=b.id)
        )
    assert str(exc_info.value) == "Invalid permission hierarchy"


def test_update_permission_not_found(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(NotFoundError):
        permission_service.update_permission(
            seeded_uow, uuid4(), PermissionUpdate(name="X")
        )


def test_delete_system_permission_rejected(seeded_uow: FakeUnitOfWork) -> None:
    item_read_id = _find_id(seeded_uow, P.ITEM_READ)
    with pytest.raises(RuleViolationError) as exc_info:
        permission_service.delete_permission(seeded_uow, item_read_id)
    assert str(exc_info.value) == "System permissions cannot be deleted"


def test_delete_permission_with_children_rejected(seeded_uow: FakeUnitOfWork) -> None:
    menu_id = _find_id(seeded_uow, P.MENU_ROLE)
    parent = permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="x:parent", name="Parent", type="menu", parent_id=menu_id
        ),
    )
    permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="x:child", name="Child", type="menu", parent_id=parent.id
        ),
    )
    with pytest.raises(ConflictError) as exc_info:
        permission_service.delete_permission(seeded_uow, parent.id)
    assert str(exc_info.value) == "Permission has children"


def test_delete_permission_ok(seeded_uow: FakeUnitOfWork) -> None:
    menu_id = _find_id(seeded_uow, P.MENU_ROLE)
    permission = permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="role:export", name="Export", type="button", parent_id=menu_id
        ),
    )
    permission_service.delete_permission(seeded_uow, permission.id)
    assert seeded_uow.permissions.get(permission.id) is None


def test_permission_tree_orphans_as_roots_sorted(seeded_uow: FakeUnitOfWork) -> None:
    permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="z:last", name="Z", type="menu", parent_id=None, sort_order=900
        ),
    )
    permission_service.create_permission(
        seeded_uow,
        PermissionCreate(
            code="a:first", name="A", type="menu", parent_id=None, sort_order=1
        ),
    )
    tree = permission_service.permission_tree(seeded_uow)
    root_codes = [node.code for node in tree]
    # sort_order 升序：a:first(1) → DIR_SYSTEM(100) → z:last(900)
    # （item:* 按钮也是根节点且 sort_order 200-203，故只断言相对顺序）
    assert root_codes.index("a:first") < root_codes.index(P.DIR_SYSTEM)
    assert root_codes.index(P.DIR_SYSTEM) < root_codes.index("z:last")
    system_node = tree[root_codes.index(P.DIR_SYSTEM)]
    menu_codes = [child.code for child in system_node.children]
    assert P.MENU_ROLE in menu_codes


def test_permission_tree_orphan_parent_treated_as_root(
    seeded_uow: FakeUnitOfWork,
) -> None:
    # 手动插入一个父不存在的节点（模拟数据损坏）
    from app.domain.entities import PermissionEntity

    seeded_uow.permissions.add(
        PermissionEntity(
            id=uuid4(),
            code="orphan:x",
            name="Orphan",
            type="button",
            parent_id=uuid4(),
        )
    )
    tree = permission_service.permission_tree(seeded_uow)
    assert any(node.code == "orphan:x" for node in tree)


def test_list_permissions_flat(seeded_uow: FakeUnitOfWork) -> None:
    assert len(permission_service.list_permissions(seeded_uow)) == 27
