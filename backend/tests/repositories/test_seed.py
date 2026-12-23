"""种子幂等性测试（T-3-11；§4.7，经 build_runtime + SQLite 文件）。"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.config import settings as app_settings
from app.domain.entities import PermissionEntity
from app.initial_data import init_db
from app.persistence.runtime import PersistenceRuntime, build_runtime
from app.persistence.sql.tables import Base


def make_test_settings(tmp_path: Path) -> Settings:
    return Settings(
        SECRET_KEY="test-secret",
        PROJECT_NAME="Seed Test",
        FIRST_SUPERUSER="super@example.com",
        FIRST_SUPERUSER_PASSWORD="test-password",
        DATABASE_URL=f"sqlite:///{tmp_path / 'seed.db'}",
    )


@pytest.fixture()
def seed_runtime(tmp_path: Path) -> Iterator[PersistenceRuntime]:
    rt = build_runtime(make_test_settings(tmp_path))
    Base.metadata.create_all(rt.engine)
    yield rt
    rt.dispose()


def test_seed_twice_idempotent(seed_runtime: PersistenceRuntime) -> None:
    uow1 = seed_runtime.create_uow()
    try:
        report1 = init_db(uow1)
    finally:
        uow1.close()
    assert report1.permissions_created == 27
    assert report1.roles_created == 3
    assert report1.user_created is True
    assert report1.user_role_bound is True

    uow2 = seed_runtime.create_uow()
    try:
        report2 = init_db(uow2)
    finally:
        uow2.close()
    assert report2.permissions_created == 0
    assert report2.roles_created == 0
    assert report2.user_created is False
    assert report2.user_role_bound is False

    uow3 = seed_runtime.create_uow()
    try:
        assert len(uow3.permissions.list()) == 27
        _, role_total = uow3.roles.list(skip=0, limit=100)
        assert role_total == 3

        super_admin = uow3.roles.get_by_code("super_admin")
        admin = uow3.roles.get_by_code("admin")
        user_role = uow3.roles.get_by_code("user")
        assert super_admin is not None and admin is not None
        assert user_role is not None
        assert len(uow3.roles.get_permission_ids(super_admin.id)) == 27
        assert len(uow3.roles.get_permission_ids(admin.id)) == 24
        assert len(uow3.roles.get_permission_ids(user_role.id)) == 4

        # seed 读取 app.core.config 单例 settings（.env），非测试自建 Settings
        superuser = uow3.users.get_by_email(app_settings.FIRST_SUPERUSER)
        assert superuser is not None
        assert superuser.is_superuser is True
        assert len(uow3.users.get_role_ids(superuser.id)) == 1
    finally:
        uow3.close()


def test_system_permission_display_not_overwritten(
    seed_runtime: PersistenceRuntime,
) -> None:
    uow = seed_runtime.create_uow()
    try:
        init_db(uow)
        perm = uow.permissions.get_by_code("role:read")
        assert perm is not None
        uow.permissions.save(replace(perm, name="自定义名称", icon="Custom"))
        uow.commit()

        init_db(uow)
        after = uow.permissions.get_by_code("role:read")
        assert after is not None
        assert after.name == "自定义名称"
        assert after.icon == "Custom"
    finally:
        uow.close()


def test_admin_permissions_only_on_first_creation(
    seed_runtime: PersistenceRuntime,
) -> None:
    uow = seed_runtime.create_uow()
    try:
        init_db(uow)
        admin = uow.roles.get_by_code("admin")
        assert admin is not None
        keep = uow.roles.get_permission_ids(admin.id)[:5]
        uow.roles.set_permissions(admin.id, keep)
        uow.commit()

        init_db(uow)
        assert set(uow.roles.get_permission_ids(admin.id)) == set(keep)
    finally:
        uow.close()


def test_super_admin_force_corrected_every_run(
    seed_runtime: PersistenceRuntime,
) -> None:
    uow = seed_runtime.create_uow()
    try:
        init_db(uow)
        super_admin = uow.roles.get_by_code("super_admin")
        assert super_admin is not None
        uow.roles.save(replace(super_admin, data_scope="SELF", is_active=False))
        uow.roles.set_permissions(super_admin.id, [])
        uow.commit()

        report = init_db(uow)
        assert report.roles_force_fixed == 1
        after = uow.roles.get_by_code("super_admin")
        assert after is not None
        assert after.data_scope == "ALL"
        assert after.is_active is True
        assert len(uow.roles.get_permission_ids(after.id)) == 27
    finally:
        uow.close()


def test_unknown_system_permission_never_deleted(
    seed_runtime: PersistenceRuntime,
) -> None:
    uow = seed_runtime.create_uow()
    try:
        init_db(uow)
        stray = uow.permissions.add(
            PermissionEntity(
                id=uuid.uuid4(),
                code="zz:custom",
                name="遗留权限",
                type="button",
                is_system=True,
            )
        )
        uow.commit()

        report = init_db(uow)
        assert report.permissions_unknown_system == 1
        assert uow.permissions.get(stray.id) is not None
        assert len(uow.permissions.list()) == 28
    finally:
        uow.close()
