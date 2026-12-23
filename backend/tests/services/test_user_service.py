"""user_service 单测：默认角色绑定、防提权、令牌版本、角色分配。"""

import logging
from dataclasses import replace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RuleViolationError,
)
from app.core.security import get_password_hash
from app.domain.entities import DepartmentEntity, UserEntity
from app.schemas.user import (
    UpdatePassword,
    UserCreate,
    UserUpdate,
    UserUpdateMe,
)
from app.services import user_service
from tests.services.conftest import FakeUnitOfWork


def test_create_user_binds_default_role(seeded_uow: FakeUnitOfWork) -> None:
    dto = UserCreate(email="new@example.com", password="Secret123!", full_name="New")
    user = user_service.create_user(seeded_uow, dto)
    role_codes = [role.code for role in seeded_uow.users.get_roles(user.id)]
    assert role_codes == ["user"]
    assert seeded_uow.commits == 1


def test_create_user_default_role_missing_warns(
    uow: FakeUnitOfWork, caplog: pytest.LogCaptureFixture
) -> None:
    dto = UserCreate(email="orphan@example.com", password="Secret123!")
    with caplog.at_level(logging.WARNING, logger="app.services.user_service"):
        user = user_service.create_user(uow, dto)
    assert any("Default role" in record.getMessage() for record in caplog.records)
    assert uow.users.get_roles(user.id) == []


def test_create_user_duplicate_email_admin_entry(seeded_uow: FakeUnitOfWork) -> None:
    dto = UserCreate(email="user@example.com", password="Secret123!")
    with pytest.raises(RuleViolationError) as exc_info:
        user_service.create_user(seeded_uow, dto)
    assert (
        str(exc_info.value) == "The user with this email already exists in the system."
    )


def test_create_user_duplicate_email_signup(seeded_uow: FakeUnitOfWork) -> None:
    dto = UserCreate(email="user@example.com", password="Secret123!")
    with pytest.raises(RuleViolationError) as exc_info:
        user_service.create_user(seeded_uow, dto, is_self_signup=True)
    assert (
        str(exc_info.value) == "The user with this email already exists in the system"
    )


def test_update_me_email_conflict(seeded_uow: FakeUnitOfWork) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    assert admin is not None
    with pytest.raises(ConflictError) as exc_info:
        user_service.update_me(
            seeded_uow, admin, UserUpdateMe(email="user@example.com")
        )
    assert str(exc_info.value) == "User with this email already exists"


def test_update_me_ok(seeded_uow: FakeUnitOfWork) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    assert admin is not None
    updated = user_service.update_me(seeded_uow, admin, UserUpdateMe(full_name="Admin"))
    assert updated.full_name == "Admin"
    assert updated.email == admin.email


def test_update_password_wrong_current(seeded_uow: FakeUnitOfWork) -> None:
    # 使用有效哈希（"x"*32 不是有效哈希格式）
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    user = seeded_uow.users.save(
        replace(user, hashed_password=get_password_hash("OldPass1!"))
    )
    with pytest.raises(RuleViolationError) as exc_info:
        user_service.update_password(
            seeded_uow,
            user,
            UpdatePassword(current_password="wrongpass", new_password="NewPass1!"),
        )
    assert str(exc_info.value) == "Incorrect password"


def test_update_password_same_password(seeded_uow: FakeUnitOfWork) -> None:
    # 使用有效哈希
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    user = seeded_uow.users.save(
        replace(user, hashed_password=get_password_hash("SamePass1!"))
    )
    # 当前密码和新密码必须相同
    with pytest.raises(RuleViolationError) as exc_info:
        user_service.update_password(
            seeded_uow,
            user,
            UpdatePassword(current_password="SamePass1!", new_password="SamePass1!"),
        )
    assert str(exc_info.value) == "New password cannot be the same as the current one"


def test_update_password_too_short() -> None:
    # pydantic min_length=8 先于服务层拦截；仅防直接调用服务层绕过
    with pytest.raises(ValidationError):
        UpdatePassword(current_password="whatever", new_password="short")


def test_update_password_bumps_token_version(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    seeded_uow.users.save(
        UserEntity(
            id=user.id,
            email=user.email,
            hashed_password=get_password_hash("OldPass1!"),
            token_version=2,
        )
    )
    current = seeded_uow.users.get(user.id)
    assert current is not None
    updated = user_service.update_password(
        seeded_uow,
        current,
        UpdatePassword(current_password="OldPass1!", new_password="NewPass1!"),
    )
    assert updated.token_version == 3


def test_update_user_not_found(seeded_uow: FakeUnitOfWork) -> None:
    actor = seeded_uow.users.get_by_email("admin@example.com")
    assert actor is not None
    with pytest.raises(NotFoundError) as exc_info:
        user_service.update_user(seeded_uow, actor, uuid4(), UserUpdate(full_name="x"))
    assert str(exc_info.value) == "The user with this id does not exist in the system"


def test_update_user_non_superuser_touching_superuser(
    seeded_uow: FakeUnitOfWork,
) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    target = seeded_uow.users.get_by_email("super@example.com")
    assert admin is not None and target is not None
    with pytest.raises(ForbiddenError) as exc_info:
        user_service.update_user(
            seeded_uow, admin, target.id, UserUpdate(full_name="hijack")
        )
    assert str(exc_info.value) == "The user doesn't have enough privileges"


def test_update_user_non_superuser_passing_is_superuser(
    seeded_uow: FakeUnitOfWork,
) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    assert admin is not None and target is not None
    with pytest.raises(ForbiddenError):
        user_service.update_user(
            seeded_uow, admin, target.id, UserUpdate(is_superuser=True)
        )


def test_update_user_superuser_can_set_is_superuser(seeded_uow: FakeUnitOfWork) -> None:
    actor = seeded_uow.users.get_by_email("super@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    assert actor is not None and target is not None
    updated = user_service.update_user(
        seeded_uow, actor, target.id, UserUpdate(is_superuser=True)
    )
    assert updated.is_superuser is True


def test_update_user_deactivate_bumps_token_version(seeded_uow: FakeUnitOfWork) -> None:
    actor = seeded_uow.users.get_by_email("super@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    assert actor is not None and target is not None
    seeded_uow.users.save(
        UserEntity(
            id=target.id,
            email=target.email,
            hashed_password=target.hashed_password,
            token_version=1,
        )
    )
    current = seeded_uow.users.get(target.id)
    assert current is not None
    updated = user_service.update_user(
        seeded_uow, actor, target.id, UserUpdate(is_active=False)
    )
    assert updated.is_active is False
    assert updated.token_version == 2


def test_update_user_department_null_moves_out(seeded_uow: FakeUnitOfWork) -> None:
    dept = make_department_for_test(seeded_uow)
    actor = seeded_uow.users.get_by_email("super@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    assert actor is not None and target is not None
    seeded_uow.users.save(
        UserEntity(
            id=target.id,
            email=target.email,
            hashed_password=target.hashed_password,
            department_id=dept.id,
        )
    )
    current = seeded_uow.users.get(target.id)
    assert current is not None
    updated = user_service.update_user(
        seeded_uow, actor, target.id, UserUpdate(department_id=None)
    )
    assert updated.department_id is None


def make_department_for_test(uow: FakeUnitOfWork) -> DepartmentEntity:
    department_id = uuid4()
    return uow.departments.add(
        DepartmentEntity(
            id=department_id, name="D", code="D1", path=f"/{department_id}/"
        )
    )


def test_delete_user_self_forbidden(seeded_uow: FakeUnitOfWork) -> None:
    """仅超管自删被禁止（模板语义：普通用户可经 /users/me 自删）。"""
    actor = seeded_uow.users.get_by_email("super@example.com")
    assert actor is not None and actor.is_superuser
    with pytest.raises(ForbiddenError) as exc_info:
        user_service.delete_user(seeded_uow, actor, actor.id)
    assert str(exc_info.value) == "Super users are not allowed to delete themselves"


def test_delete_user_non_superuser_deleting_superuser(
    seeded_uow: FakeUnitOfWork,
) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    target = seeded_uow.users.get_by_email("super@example.com")
    assert admin is not None and target is not None
    with pytest.raises(ForbiddenError) as exc_info:
        user_service.delete_user(seeded_uow, admin, target.id)
    assert str(exc_info.value) == "The user doesn't have enough privileges"


def test_delete_user_clears_roles_and_deletes(seeded_uow: FakeUnitOfWork) -> None:
    actor = seeded_uow.users.get_by_email("super@example.com")
    target = seeded_uow.users.get_by_email("admin@example.com")
    assert actor is not None and target is not None
    assert seeded_uow.users.get_roles(target.id)  # 有角色
    user_service.delete_user(seeded_uow, actor, target.id)
    assert seeded_uow.users.get(target.id) is None
    assert seeded_uow.users.get_role_ids(target.id) == []


def test_set_user_roles_dedupe_and_replace(seeded_uow: FakeUnitOfWork) -> None:
    actor = seeded_uow.users.get_by_email("super@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    admin_role = seeded_uow.roles.get_by_code("admin")
    assert actor is not None and target is not None and admin_role is not None
    user_service.set_user_roles(
        seeded_uow, target.id, [admin_role.id, admin_role.id], actor=actor
    )
    assert seeded_uow.users.get_role_ids(target.id) == [admin_role.id]


def test_set_user_roles_unknown_role(seeded_uow: FakeUnitOfWork) -> None:
    actor = seeded_uow.users.get_by_email("super@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    assert actor is not None and target is not None
    with pytest.raises(Exception) as exc_info:
        user_service.set_user_roles(seeded_uow, target.id, [uuid4()], actor=actor)
    assert str(exc_info.value).startswith("Role not found:")


def test_set_user_roles_non_superuser_assigning_super_admin(
    seeded_uow: FakeUnitOfWork,
) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    target = seeded_uow.users.get_by_email("user@example.com")
    super_role = seeded_uow.roles.get_by_code("super_admin")
    assert admin is not None and target is not None and super_role is not None
    with pytest.raises(ForbiddenError):
        user_service.set_user_roles(seeded_uow, target.id, [super_role.id], actor=admin)


def test_set_user_roles_non_superuser_removing_super_admin(
    seeded_uow: FakeUnitOfWork,
) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    target = seeded_uow.users.get_by_email("super@example.com")
    assert admin is not None and target is not None
    with pytest.raises(ForbiddenError):
        user_service.set_user_roles(seeded_uow, target.id, [], actor=admin)


def test_list_users_filters(seeded_uow: FakeUnitOfWork) -> None:
    users, total = user_service.list_users(seeded_uow, skip=0, limit=10, q="user@")
    assert total == 1
    assert users[0].email == "user@example.com"
    _, total_dept = user_service.list_users(
        seeded_uow, skip=0, limit=10, department_id=None
    )
    assert total_dept == 3
