"""role_service 单测：CRUD、防环、系统角色保护、权限/数据范围分配。"""

from uuid import uuid4

import pytest

from app.core.exceptions import ConflictError, NotFoundError, RuleViolationError
from app.schemas.role import RoleCreate, RoleUpdate
from app.services import role_service
from tests.services.conftest import FakeUnitOfWork, make_department


def test_create_role_duplicate_code(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(ConflictError) as exc_info:
        role_service.create_role(seeded_uow, RoleCreate(code="admin", name="X"))
    assert str(exc_info.value) == "Role code already exists"


def test_create_role_invalid_data_scope(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.create_role(
            seeded_uow, RoleCreate(code="bad", name="X", data_scope="UNIVERSE")
        )
    assert str(exc_info.value) == "Invalid data scope"


def test_create_role_parent_not_found(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(NotFoundError):
        role_service.create_role(
            seeded_uow, RoleCreate(code="child", name="X", parent_id=uuid4())
        )


def test_create_role_with_permissions_and_departments(
    seeded_uow: FakeUnitOfWork,
) -> None:
    code_to_id = {p.code: p.id for p in seeded_uow.permissions.list()}
    dept = seeded_uow.departments.list()
    role = role_service.create_role(
        seeded_uow,
        RoleCreate(
            code="editor",
            name="Editor",
            permission_ids=[code_to_id["item:read"], code_to_id["item:create"]],
            department_ids=[dept[0].id] if dept else [],
        ),
    )
    assert len(seeded_uow.roles.get_permission_ids(role.id)) == 2


def test_create_role_unknown_permission(seeded_uow: FakeUnitOfWork) -> None:
    missing = uuid4()
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.create_role(
            seeded_uow, RoleCreate(code="x1", name="X", permission_ids=[missing])
        )
    assert str(exc_info.value) == f"Permission not found: {missing}"


def test_create_role_dedupe_permission_ids(seeded_uow: FakeUnitOfWork) -> None:
    code_to_id = {p.code: p.id for p in seeded_uow.permissions.list()}
    pid = code_to_id["item:read"]
    role = role_service.create_role(
        seeded_uow, RoleCreate(code="dup", name="X", permission_ids=[pid, pid, pid])
    )
    assert seeded_uow.roles.get_permission_ids(role.id) == [pid]


def test_create_role_self_parent_rejected(seeded_uow: FakeUnitOfWork) -> None:
    # 先创建再自引用（create 时 id 未知，自引用通过 update 路径测试）
    role = role_service.create_role(seeded_uow, RoleCreate(code="selfref", name="X"))
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.update_role(seeded_uow, role.id, RoleUpdate(parent_id=role.id))
    assert str(exc_info.value) == "Role hierarchy cycle detected"


def test_create_role_cycle_rejected(seeded_uow: FakeUnitOfWork) -> None:
    a = role_service.create_role(seeded_uow, RoleCreate(code="a", name="A"))
    b = role_service.create_role(
        seeded_uow, RoleCreate(code="b", name="B", parent_id=a.id)
    )
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.update_role(seeded_uow, a.id, RoleUpdate(parent_id=b.id))
    assert str(exc_info.value) == "Role hierarchy cycle detected"


def test_update_role_super_admin_protected(seeded_uow: FakeUnitOfWork) -> None:
    super_role = seeded_uow.roles.get_by_code("super_admin")
    assert super_role is not None
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.update_role(
            seeded_uow, super_role.id, RoleUpdate(data_scope="SELF")
        )
    assert str(exc_info.value) == "Super admin role cannot be modified"
    with pytest.raises(RuleViolationError):
        role_service.update_role(seeded_uow, super_role.id, RoleUpdate(is_active=False))


def test_update_role_parent_cleared_with_null(seeded_uow: FakeUnitOfWork) -> None:
    child = role_service.create_role(
        seeded_uow, RoleCreate(code="child1", name="C", parent_id=None)
    )
    parent = role_service.create_role(seeded_uow, RoleCreate(code="parent1", name="P"))
    role_service.update_role(seeded_uow, child.id, RoleUpdate(parent_id=parent.id))
    updated = role_service.update_role(seeded_uow, child.id, RoleUpdate(parent_id=None))
    assert updated.parent_id is None


def test_delete_role_system_rejected(seeded_uow: FakeUnitOfWork) -> None:
    user_role = seeded_uow.roles.get_by_code("user")
    assert user_role is not None
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.delete_role(seeded_uow, user_role.id)
    assert str(exc_info.value) == "System roles cannot be deleted"


def test_delete_role_clears_links(seeded_uow: FakeUnitOfWork) -> None:
    code_to_id = {p.code: p.id for p in seeded_uow.permissions.list()}
    role = role_service.create_role(
        seeded_uow,
        RoleCreate(code="temp", name="T", permission_ids=[code_to_id["item:read"]]),
    )
    seeded_uow.roles.set_departments(role.id, [])
    role_service.delete_role(seeded_uow, role.id)
    assert seeded_uow.roles.get(role.id) is None
    assert seeded_uow.roles.get_permission_ids(role.id) == []
    assert seeded_uow.roles.get_department_ids(role.id) == []


def test_set_role_permissions_replaces_and_dedupes(seeded_uow: FakeUnitOfWork) -> None:
    code_to_id = {p.code: p.id for p in seeded_uow.permissions.list()}
    role = role_service.create_role(seeded_uow, RoleCreate(code="p1", name="P"))
    a, b = code_to_id["item:read"], code_to_id["item:create"]
    role_service.set_role_permissions(seeded_uow, role.id, [a, b, a])
    assert seeded_uow.roles.get_permission_ids(role.id) == [a, b]


def test_set_role_permissions_super_admin_rejected(seeded_uow: FakeUnitOfWork) -> None:
    super_role = seeded_uow.roles.get_by_code("super_admin")
    assert super_role is not None
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.set_role_permissions(seeded_uow, super_role.id, [])
    assert str(exc_info.value) == "Super admin permissions cannot be modified"


def test_set_role_permissions_unknown_permission(seeded_uow: FakeUnitOfWork) -> None:
    role = role_service.create_role(seeded_uow, RoleCreate(code="p2", name="P"))
    missing = uuid4()
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.set_role_permissions(seeded_uow, role.id, [missing])
    assert str(exc_info.value) == f"Permission not found: {missing}"


def test_set_role_data_scope_custom_requires_departments(
    seeded_uow: FakeUnitOfWork,
) -> None:
    role = role_service.create_role(seeded_uow, RoleCreate(code="d1", name="D"))
    dept = make_department(seeded_uow, "d1x")
    updated = role_service.set_role_data_scope(seeded_uow, role.id, "CUSTOM", [dept.id])
    assert updated.data_scope == "CUSTOM"
    assert seeded_uow.roles.get_department_ids(role.id) == [dept.id]


def test_set_role_data_scope_non_custom_clears_departments(
    seeded_uow: FakeUnitOfWork,
) -> None:
    role = role_service.create_role(seeded_uow, RoleCreate(code="d2", name="D"))
    dept = make_department(seeded_uow, "d2x")
    role_service.set_role_data_scope(seeded_uow, role.id, "CUSTOM", [dept.id])
    role_service.set_role_data_scope(seeded_uow, role.id, "SELF", [])
    assert seeded_uow.roles.get_department_ids(role.id) == []


def test_set_role_data_scope_unknown_department(seeded_uow: FakeUnitOfWork) -> None:
    role = role_service.create_role(seeded_uow, RoleCreate(code="d3", name="D"))
    missing = uuid4()
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.set_role_data_scope(seeded_uow, role.id, "CUSTOM", [missing])
    assert str(exc_info.value) == f"Department not found: {missing}"


def test_set_role_data_scope_super_admin_rejected(seeded_uow: FakeUnitOfWork) -> None:
    super_role = seeded_uow.roles.get_by_code("super_admin")
    assert super_role is not None
    with pytest.raises(RuleViolationError) as exc_info:
        role_service.set_role_data_scope(seeded_uow, super_role.id, "SELF", [])
    assert str(exc_info.value) == "Super admin data scope cannot be modified"


def test_get_role_detail_effective_permissions(seeded_uow: FakeUnitOfWork) -> None:
    child = role_service.create_role(
        seeded_uow, RoleCreate(code="child2", name="C", parent_id=None)
    )
    parent = seeded_uow.roles.get_by_code("admin")
    assert parent is not None
    role_service.update_role(seeded_uow, child.id, RoleUpdate(parent_id=parent.id))
    detail = role_service.get_role_detail(seeded_uow, child.id)
    admin_effective = role_service.get_role_detail(seeded_uow, parent.id)
    assert set(detail.effective_permission_ids) == set(
        admin_effective.effective_permission_ids
    )


def test_get_role_not_found(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(NotFoundError) as exc_info:
        role_service.get_role_detail(seeded_uow, uuid4())
    assert str(exc_info.value) == "Role not found"
