"""SqlRoleRepository 行为测试（T-3-11）。"""

from __future__ import annotations

from app.repositories.sql.uow import SqlAlchemyUnitOfWork
from tests.repositories.conftest import (
    make_department,
    make_permission,
    make_role,
    make_user,
)


def test_get_by_code_and_list(uow: SqlAlchemyUnitOfWork) -> None:
    uow.roles.add(make_role("admin", "管理员"))
    uow.roles.add(make_role("viewer", "观察者"))
    assert uow.roles.get_by_code("admin") is not None
    rows, total = uow.roles.list(skip=0, limit=10)
    assert total == 2
    rows, total = uow.roles.list(skip=0, limit=10, q="管理")
    assert total == 1
    assert rows[0].code == "admin"


def test_set_permissions_full_replace(uow: SqlAlchemyUnitOfWork) -> None:
    p1 = uow.permissions.add(make_permission("p1"))
    p2 = uow.permissions.add(make_permission("p2"))
    p3 = uow.permissions.add(make_permission("p3"))
    role = uow.roles.add(make_role("r1"))

    uow.roles.set_permissions(role.id, [p1.id, p2.id])
    assert set(uow.roles.get_permission_ids(role.id)) == {p1.id, p2.id}

    uow.roles.set_permissions(role.id, [p2.id, p3.id])
    assert set(uow.roles.get_permission_ids(role.id)) == {p2.id, p3.id}

    codes = uow.roles.get_permission_codes_for_roles([role.id])
    assert codes == {"p2", "p3"}

    uow.roles.set_permissions(role.id, [])
    assert uow.roles.get_permission_codes_for_roles([role.id]) == set()


def test_get_permission_codes_for_roles_empty_and_multi(
    uow: SqlAlchemyUnitOfWork,
) -> None:
    assert uow.roles.get_permission_codes_for_roles([]) == set()
    p1 = uow.permissions.add(make_permission("x"))
    r1 = uow.roles.add(make_role("r1"))
    r2 = uow.roles.add(make_role("r2"))
    uow.roles.set_permissions(r1.id, [p1.id])
    uow.roles.set_permissions(r2.id, [])
    assert uow.roles.get_permission_codes_for_roles([r1.id, r2.id]) == {"x"}


def test_set_departments_full_replace(uow: SqlAlchemyUnitOfWork) -> None:
    d1 = uow.departments.add(make_department("D1", "d1"))
    d2 = uow.departments.add(make_department("D2", "d2"))
    role = uow.roles.add(make_role("r1", data_scope="CUSTOM"))
    uow.roles.set_departments(role.id, [d1.id])
    assert uow.roles.get_department_ids(role.id) == [d1.id]
    uow.roles.set_departments(role.id, [d2.id, d1.id])
    assert set(uow.roles.get_department_ids(role.id)) == {d1.id, d2.id}


def test_list_children_and_count_users(uow: SqlAlchemyUnitOfWork) -> None:
    parent = uow.roles.add(make_role("parent"))
    child = uow.roles.add(make_role("child", parent_id=parent.id))
    uow.roles.add(make_role("other"))
    children = uow.roles.list_children(parent.id)
    assert [c.code for c in children] == ["child"]
    assert uow.roles.count_users(parent.id) == 0

    user = uow.users.add(make_user("u@example.com"))
    uow.users.set_roles(user.id, [parent.id, child.id])
    assert uow.roles.count_users(parent.id) == 1
    assert uow.roles.count_users(child.id) == 1
