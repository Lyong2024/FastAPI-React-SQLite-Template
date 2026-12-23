"""item_service 单测：数据范围过滤（SELF/DEPT/DEPT_AND_BELOW/superuser）、404/403。"""

from uuid import uuid4

import pytest

from app.core.exceptions import ForbiddenError, NotFoundError
from app.domain.entities import UserEntity
from app.schemas.item import ItemCreate, ItemUpdate
from app.services import item_service, role_service
from tests.services.conftest import (
    FakeUnitOfWork,
    make_department,
    make_item,
    make_user,
)


def _superuser(seeded_uow: FakeUnitOfWork) -> UserEntity:
    superuser = seeded_uow.users.get_by_email("super@example.com")
    assert superuser is not None
    return superuser


def test_list_items_superuser_sees_all(seeded_uow: FakeUnitOfWork) -> None:
    superuser = _superuser(seeded_uow)
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    make_item(seeded_uow, superuser, title="own")
    make_item(seeded_uow, user, title="other")
    items, total = item_service.list_items(seeded_uow, superuser, skip=0, limit=10)
    assert total == 2
    assert len(items) == 2


def test_list_items_self_scope(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    own = make_item(seeded_uow, user, title="mine")
    make_item(seeded_uow, _superuser(seeded_uow), title="theirs")
    items, total = item_service.list_items(seeded_uow, user, skip=0, limit=10)
    assert total == 1
    assert items[0].id == own.id


def test_list_items_dept_scope(seeded_uow: FakeUnitOfWork) -> None:
    user_role = seeded_uow.roles.get_by_code("user")
    assert user_role is not None
    role_service.set_role_data_scope(seeded_uow, user_role.id, "DEPT", [])
    dept = make_department(seeded_uow, "dep")
    user = make_user(
        seeded_uow, "deptuser@example.com", department_id=dept.id, role_codes=["user"]
    )
    in_dept = make_item(seeded_uow, user, department_id=dept.id)
    make_item(seeded_uow, user, department_id=None)  # SELF 语义在 DEPT 下不贡献
    items, total = item_service.list_items(seeded_uow, user, skip=0, limit=10)
    assert total == 1
    assert items[0].id == in_dept.id


def test_list_items_dept_and_below_scope(seeded_uow: FakeUnitOfWork) -> None:
    user_role = seeded_uow.roles.get_by_code("user")
    assert user_role is not None
    role_service.set_role_data_scope(seeded_uow, user_role.id, "DEPT_AND_BELOW", [])
    root = make_department(seeded_uow, "root")
    child = make_department(seeded_uow, "child", parent=root)
    user = make_user(
        seeded_uow, "dbuser@example.com", department_id=root.id, role_codes=["user"]
    )
    make_item(seeded_uow, user, department_id=root.id)
    make_item(seeded_uow, user, department_id=child.id)
    items, total = item_service.list_items(seeded_uow, user, skip=0, limit=10)
    assert total == 2
    assert len(items) == 2


def test_get_item_not_found(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    with pytest.raises(NotFoundError) as exc_info:
        item_service.get_item(seeded_uow, user, uuid4())
    assert str(exc_info.value) == "Item not found"


def test_get_item_out_of_scope_forbidden(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    item = make_item(seeded_uow, _superuser(seeded_uow))
    with pytest.raises(ForbiddenError) as exc_info:
        item_service.get_item(seeded_uow, user, item.id)
    assert str(exc_info.value) == "Not enough permissions"


def test_create_item_uses_owner_department(seeded_uow: FakeUnitOfWork) -> None:
    dept = make_department(seeded_uow, "cd")
    user = make_user(
        seeded_uow, "create@example.com", department_id=dept.id, role_codes=["user"]
    )
    item = item_service.create_item(seeded_uow, user, ItemCreate(title="New"))
    assert item.id is not None
    assert item.owner_id == user.id
    assert item.department_id == dept.id
    assert seeded_uow.items.get(item.id) is item
    assert seeded_uow.commits == 1


def test_update_item_ok(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    item = make_item(seeded_uow, user)
    updated = item_service.update_item(
        seeded_uow, user, item.id, ItemUpdate(title="Renamed", description="desc")
    )
    assert updated.title == "Renamed"
    assert updated.description == "desc"
    stored = seeded_uow.items.get(item.id)
    assert stored is not None
    assert stored.title == "Renamed"


def test_update_item_out_of_scope_forbidden(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    item = make_item(seeded_uow, _superuser(seeded_uow))
    with pytest.raises(ForbiddenError):
        item_service.update_item(seeded_uow, user, item.id, ItemUpdate(title="Nope"))


def test_delete_item_ok(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    item = make_item(seeded_uow, user)
    item_service.delete_item(seeded_uow, user, item.id)
    assert seeded_uow.items.get(item.id) is None
