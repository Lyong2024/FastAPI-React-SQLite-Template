"""department_service 单测：code 校验、路径生成、移动防环、删除保护。"""

from uuid import uuid4

import pytest

from app.core.exceptions import ConflictError, NotFoundError, RuleViolationError
from app.schemas.department import DepartmentCreate, DepartmentUpdate
from app.services import department_service
from tests.services.conftest import FakeUnitOfWork, make_department, make_user


def test_create_department_root_path(seeded_uow: FakeUnitOfWork) -> None:
    dept = department_service.create_department(
        seeded_uow, DepartmentCreate(name="Root", code="root1")
    )
    assert dept.path == f"/{dept.id}/"


def test_create_department_child_path(seeded_uow: FakeUnitOfWork) -> None:
    root = make_department(seeded_uow, "root2")
    child = department_service.create_department(
        seeded_uow, DepartmentCreate(name="Child", code="child1", parent_id=root.id)
    )
    assert child.path == f"{root.path}{child.id}/"


def test_create_department_invalid_code(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(RuleViolationError) as exc_info:
        department_service.create_department(
            seeded_uow, DepartmentCreate(name="X", code="bad code")
        )
    assert str(exc_info.value) == "Invalid department code"


def test_create_department_duplicate_code(seeded_uow: FakeUnitOfWork) -> None:
    make_department(seeded_uow, "dup1")
    with pytest.raises(ConflictError) as exc_info:
        department_service.create_department(
            seeded_uow, DepartmentCreate(name="X", code="dup1")
        )
    assert str(exc_info.value) == "Department code already exists"


def test_create_department_parent_not_found(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(NotFoundError):
        department_service.create_department(
            seeded_uow,
            DepartmentCreate(name="X", code="px1", parent_id=uuid4()),
        )


def test_update_department_move_rewrites_subtree(seeded_uow: FakeUnitOfWork) -> None:
    root = make_department(seeded_uow, "rt")
    mid = make_department(seeded_uow, "md", parent=root)
    leaf = make_department(seeded_uow, "lf", parent=mid)
    new_root = make_department(seeded_uow, "nr")
    department_service.update_department(
        seeded_uow, mid.id, DepartmentUpdate(parent_id=new_root.id)
    )
    # fake 仓储重写后返回新实体，须重新获取（实体为冻结 dataclass）
    stored_mid = seeded_uow.departments.get(mid.id)
    stored_leaf = seeded_uow.departments.get(leaf.id)
    assert stored_mid is not None and stored_mid.path == f"{new_root.path}{mid.id}/"
    assert (
        stored_leaf is not None
        and stored_leaf.path == f"{new_root.path}{mid.id}/{leaf.id}/"
    )


def test_update_department_move_into_own_subtree_rejected(
    seeded_uow: FakeUnitOfWork,
) -> None:
    root = make_department(seeded_uow, "r1")
    child = make_department(seeded_uow, "c1", parent=root)
    grandchild = make_department(seeded_uow, "g1", parent=child)
    with pytest.raises(RuleViolationError) as exc_info:
        department_service.update_department(
            seeded_uow, root.id, DepartmentUpdate(parent_id=grandchild.id)
        )
    assert str(exc_info.value) == "Cannot move department into its own subtree"


def test_update_department_self_move_rejected(seeded_uow: FakeUnitOfWork) -> None:
    dept = make_department(seeded_uow, "sv")
    with pytest.raises(RuleViolationError):
        department_service.update_department(
            seeded_uow, dept.id, DepartmentUpdate(parent_id=dept.id)
        )


def test_update_department_move_to_root(seeded_uow: FakeUnitOfWork) -> None:
    root = make_department(seeded_uow, "r2")
    child = make_department(seeded_uow, "c2", parent=root)
    updated = department_service.update_department(
        seeded_uow, child.id, DepartmentUpdate(parent_id=None)
    )
    assert updated.parent_id is None
    assert updated.path == f"/{child.id}/"


def test_update_department_not_found(seeded_uow: FakeUnitOfWork) -> None:
    with pytest.raises(NotFoundError):
        department_service.update_department(
            seeded_uow, uuid4(), DepartmentUpdate(name="X")
        )


def test_update_department_name_and_active(seeded_uow: FakeUnitOfWork) -> None:
    dept = make_department(seeded_uow, "na")
    updated = department_service.update_department(
        seeded_uow, dept.id, DepartmentUpdate(name="Renamed", is_active=False)
    )
    assert updated.name == "Renamed"
    assert updated.is_active is False


def test_delete_department_with_children_rejected(seeded_uow: FakeUnitOfWork) -> None:
    root = make_department(seeded_uow, "dch")
    make_department(seeded_uow, "dci", parent=root)
    with pytest.raises(ConflictError) as exc_info:
        department_service.delete_department(seeded_uow, root.id)
    assert str(exc_info.value) == "Department has children"


def test_delete_department_with_users_rejected(seeded_uow: FakeUnitOfWork) -> None:
    dept = make_department(seeded_uow, "dus")
    user = make_user(seeded_uow, "member@example.com", department_id=dept.id)
    assert user is not None
    with pytest.raises(ConflictError) as exc_info:
        department_service.delete_department(seeded_uow, dept.id)
    assert str(exc_info.value) == "Department has users"


def test_delete_department_ok(seeded_uow: FakeUnitOfWork) -> None:
    dept = make_department(seeded_uow, "dok")
    department_service.delete_department(seeded_uow, dept.id)
    assert seeded_uow.departments.get(dept.id) is None


def test_department_tree(seeded_uow: FakeUnitOfWork) -> None:
    root = make_department(seeded_uow, "tr", sort_order=1)
    make_department(seeded_uow, "trc", parent=root, sort_order=2)
    tree = department_service.department_tree(seeded_uow)
    assert len(tree) == 1
    assert tree[0].children[0].code == "trc"
