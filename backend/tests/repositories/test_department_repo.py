"""SqlDepartmentRepository 行为测试（T-3-11；物化路径 D-04）。"""

from __future__ import annotations

import uuid

from app.repositories.sql.uow import SqlAlchemyUnitOfWork
from tests.repositories.conftest import make_department, make_user


def _build_tree(uow: SqlAlchemyUnitOfWork) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    root_id = uuid.uuid4()
    child_id = uuid.uuid4()
    grandchild_id = uuid.uuid4()
    uow.departments.add(make_department("总部", "hq", id=root_id, path=f"/{root_id}/"))
    uow.departments.add(
        make_department(
            "研发",
            "rd",
            id=child_id,
            parent_id=root_id,
            path=f"/{root_id}/{child_id}/",
        )
    )
    uow.departments.add(
        make_department(
            "一组",
            "rd-1",
            id=grandchild_id,
            parent_id=child_id,
            path=f"/{root_id}/{child_id}/{grandchild_id}/",
        )
    )
    return root_id, child_id, grandchild_id


def test_descendant_ids_includes_self(uow: SqlAlchemyUnitOfWork) -> None:
    root_id, child_id, grandchild_id = _build_tree(uow)
    assert set(uow.departments.descendant_ids(root_id)) == {
        root_id,
        child_id,
        grandchild_id,
    }
    assert set(uow.departments.descendant_ids(child_id)) == {
        child_id,
        grandchild_id,
    }
    assert uow.departments.descendant_ids(uuid.uuid4()) == []


def test_count_users_and_has_children(uow: SqlAlchemyUnitOfWork) -> None:
    root_id, child_id, grandchild_id = _build_tree(uow)
    uow.users.add(make_user("u@example.com", department_id=root_id))
    assert uow.departments.count_users(root_id) == 1
    assert uow.departments.count_users(child_id) == 0
    assert uow.departments.has_children(root_id) is True
    assert uow.departments.has_children(child_id) is True
    assert uow.departments.has_children(grandchild_id) is False


def test_rewrite_subtree_paths(uow: SqlAlchemyUnitOfWork) -> None:
    root_id, child_id, grandchild_id = _build_tree(uow)
    old_prefix = f"/{root_id}/"
    new_prefix = f"/moved/{root_id}/"
    count = uow.departments.rewrite_subtree_paths(old_prefix, new_prefix)
    assert count == 3
    root = uow.departments.get(root_id)
    assert root is not None and root.path == new_prefix
    grandchild = uow.departments.get(grandchild_id)
    assert (
        grandchild is not None
        and grandchild.path == f"{new_prefix}{child_id}/{grandchild_id}/"
    )
    assert set(uow.departments.descendant_ids(root_id)) == {
        root_id,
        child_id,
        grandchild_id,
    }
