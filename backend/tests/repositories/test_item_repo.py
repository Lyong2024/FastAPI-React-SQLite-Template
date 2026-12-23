"""SqlItemRepository 行级数据范围过滤测试（T-3-11；§4.6 OR 语义）。"""

from __future__ import annotations

import uuid
from dataclasses import replace

from app.domain.data_scope import DataScopeFilter
from app.repositories.sql.uow import SqlAlchemyUnitOfWork
from tests.repositories.conftest import make_department, make_item, make_user


def _scope(
    *,
    allow_all: bool = False,
    department_ids: frozenset[uuid.UUID] = frozenset(),
    include_self: bool = False,
) -> DataScopeFilter:
    return DataScopeFilter(
        allow_all=allow_all,
        department_ids=department_ids,
        include_self=include_self,
    )


def test_scope_filter_matrix(uow: SqlAlchemyUnitOfWork) -> None:
    alice = uow.users.add(make_user("alice@example.com"))
    bob = uow.users.add(make_user("bob@example.com"))
    d1 = uow.departments.add(make_department("D1", "d1"))
    d2 = uow.departments.add(make_department("D2", "d2"))
    i1 = uow.items.add(make_item("i1", alice.id, department_id=d1.id))
    i2 = uow.items.add(make_item("i2", alice.id, department_id=d2.id))
    i3 = uow.items.add(make_item("i3", bob.id, department_id=d1.id))
    uow.items.add(make_item("i4", bob.id))

    rows, total = uow.items.list(
        scope=_scope(allow_all=True),
        viewer_id=alice.id,
        skip=0,
        limit=10,
        is_superuser=False,
    )
    assert total == 4 and len(rows) == 4

    rows, total = uow.items.list(
        scope=_scope(), viewer_id=alice.id, skip=0, limit=10, is_superuser=True
    )
    assert total == 4 and len(rows) == 4

    rows, total = uow.items.list(
        scope=_scope(department_ids=frozenset({d1.id})),
        viewer_id=alice.id,
        skip=0,
        limit=10,
        is_superuser=False,
    )
    assert {r.id for r in rows} == {i1.id, i3.id}
    assert total == 2

    rows, total = uow.items.list(
        scope=_scope(include_self=True),
        viewer_id=alice.id,
        skip=0,
        limit=10,
        is_superuser=False,
    )
    assert {r.id for r in rows} == {i1.id, i2.id}
    assert total == 2

    rows, total = uow.items.list(
        scope=_scope(department_ids=frozenset({d1.id}), include_self=True),
        viewer_id=alice.id,
        skip=0,
        limit=10,
        is_superuser=False,
    )
    assert {r.id for r in rows} == {i1.id, i2.id, i3.id}
    assert total == 3

    rows, total = uow.items.list(
        scope=_scope(), viewer_id=alice.id, skip=0, limit=10, is_superuser=False
    )
    assert rows == [] and total == 0

    rows, total = uow.items.list(
        scope=_scope(allow_all=True),
        viewer_id=None,
        skip=1,
        limit=2,
        is_superuser=False,
    )
    assert total == 4 and len(rows) == 2


def test_count_by_department_and_save_delete(uow: SqlAlchemyUnitOfWork) -> None:
    alice = uow.users.add(make_user("alice@example.com"))
    d1 = uow.departments.add(make_department("D1", "d1"))
    uow.items.add(make_item("i1", alice.id, department_id=d1.id))
    uow.items.add(make_item("i2", alice.id, department_id=d1.id))
    assert uow.items.count_by_department(d1.id) == 2

    item = uow.items.add(make_item("i3", alice.id))
    updated = uow.items.save(replace(item, title="i3-renamed"))
    assert updated.title == "i3-renamed"
    uow.items.delete(item.id)
    assert uow.items.get(item.id) is None
