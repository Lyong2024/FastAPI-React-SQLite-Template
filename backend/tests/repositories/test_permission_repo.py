"""SqlPermissionRepository 行为测试（T-3-11）。"""

from __future__ import annotations

from dataclasses import replace

from app.repositories.sql.uow import SqlAlchemyUnitOfWork
from tests.repositories.conftest import make_permission


def test_list_ordered_by_sort_then_created(uow: SqlAlchemyUnitOfWork) -> None:
    uow.permissions.add(make_permission("a", sort_order=2))
    uow.permissions.add(make_permission("b", sort_order=1))
    uow.permissions.add(make_permission("c", sort_order=2))
    codes = [p.code for p in uow.permissions.list()]
    assert codes == ["b", "a", "c"]


def test_tree_ops(uow: SqlAlchemyUnitOfWork) -> None:
    root = uow.permissions.add(make_permission("root", type="directory"))
    child = uow.permissions.add(make_permission("child", parent_id=root.id))
    assert uow.permissions.count_children(root.id) == 1
    assert uow.permissions.count_children(child.id) == 0
    children = uow.permissions.list_children(root.id)
    assert [p.code for p in children] == ["child"]
    assert uow.permissions.get_by_code("root") is not None
    assert uow.permissions.get(child.id) is not None


def test_save_and_delete(uow: SqlAlchemyUnitOfWork) -> None:
    perm = uow.permissions.add(make_permission("p", name="old"))
    updated = uow.permissions.save(replace(perm, name="new"))
    assert updated.name == "new"
    uow.permissions.delete(perm.id)
    assert uow.permissions.get(perm.id) is None
