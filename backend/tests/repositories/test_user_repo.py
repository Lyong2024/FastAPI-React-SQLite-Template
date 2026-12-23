"""SqlUserRepository 行为测试（T-3-11）。"""

from __future__ import annotations

import uuid

from app.domain.entities import UserEntity
from app.repositories.sql.uow import SqlAlchemyUnitOfWork
from tests.repositories.conftest import make_department, make_role, make_user


def test_add_and_get(uow: SqlAlchemyUnitOfWork) -> None:
    user = uow.users.add(make_user("alice@example.com", full_name="Alice"))
    fetched = uow.users.get(user.id)
    assert fetched is not None
    assert fetched.email == "alice@example.com"
    assert fetched.full_name == "Alice"
    assert uow.users.get(uuid.uuid4()) is None


def test_get_by_email(uow: SqlAlchemyUnitOfWork) -> None:
    uow.users.add(make_user("bob@example.com"))
    assert uow.users.get_by_email("bob@example.com") is not None
    assert uow.users.get_by_email("nobody@example.com") is None


def test_list_filters_and_count(uow: SqlAlchemyUnitOfWork) -> None:
    dept = uow.departments.add(make_department("研发部", "rd"))
    uow.users.add(make_user("alice@example.com", department_id=dept.id))
    uow.users.add(make_user("bob@example.com", department_id=dept.id))
    uow.users.add(make_user("carol@example.com", full_name="Carol X"))

    rows, total = uow.users.list(skip=0, limit=10)
    assert total == 3
    assert len(rows) == 3

    rows, total = uow.users.list(skip=0, limit=10, q="ali")
    assert total == 1
    assert rows[0].email == "alice@example.com"

    rows, total = uow.users.list(skip=0, limit=10, q="CAROL")
    assert total == 1
    assert rows[0].full_name == "Carol X"

    rows, total = uow.users.list(skip=0, limit=10, department_id=dept.id)
    assert total == 2

    rows, total = uow.users.list(skip=1, limit=1)
    assert total == 3
    assert len(rows) == 1


def test_save_and_delete(uow: SqlAlchemyUnitOfWork) -> None:
    user = uow.users.add(make_user("dave@example.com"))
    updated = uow.users.save(
        UserEntity(
            id=user.id,
            email="dave2@example.com",
            hashed_password="h",
            is_active=False,
        )
    )
    assert updated.email == "dave2@example.com"
    assert uow.users.get_by_email("dave2@example.com") is not None
    uow.users.delete(user.id)
    assert uow.users.get(user.id) is None


def test_set_roles_full_replace(uow: SqlAlchemyUnitOfWork) -> None:
    r1 = uow.roles.add(make_role("r1"))
    r2 = uow.roles.add(make_role("r2"))
    r3 = uow.roles.add(make_role("r3"))
    user = uow.users.add(make_user("eve@example.com"))

    uow.users.set_roles(user.id, [r1.id, r2.id])
    assert set(uow.users.get_role_ids(user.id)) == {r1.id, r2.id}

    uow.users.set_roles(user.id, [r2.id, r3.id, r3.id])
    assert set(uow.users.get_role_ids(user.id)) == {r2.id, r3.id}

    roles = uow.users.get_roles(user.id)
    assert {role.code for role in roles} == {"r2", "r3"}

    uow.users.set_roles(user.id, [])
    assert uow.users.get_role_ids(user.id) == []
