"""仓储测试共享 fixture（自包含；不依赖根 tests/conftest.py）。

引擎：tmp_path SQLite 文件 + `tables.Base.metadata.create_all`（不走
alembic）；每个测试独立引擎，天然隔离。
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.domain.entities import (
    DepartmentEntity,
    ItemEntity,
    PermissionEntity,
    RoleEntity,
    UserEntity,
)
from app.persistence.sql.tables import Base
from app.repositories.sql.uow import SqlAlchemyUnitOfWork


@pytest.fixture()
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(f"sqlite:///{tmp_path / 'repo_test.db'}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture()
def uow(session_factory: sessionmaker[Session]) -> Iterator[SqlAlchemyUnitOfWork]:
    unit = SqlAlchemyUnitOfWork(session_factory)
    yield unit
    unit.close()


def make_user(
    email: str,
    *,
    full_name: str | None = None,
    department_id: uuid.UUID | None = None,
    is_superuser: bool = False,
) -> UserEntity:
    return UserEntity(
        id=uuid.uuid4(),
        email=email,
        hashed_password="hashed-password",
        is_active=True,
        is_superuser=is_superuser,
        full_name=full_name,
        department_id=department_id,
    )


def make_role(
    code: str,
    name: str | None = None,
    *,
    data_scope: str = "SELF",
    parent_id: uuid.UUID | None = None,
) -> RoleEntity:
    return RoleEntity(
        id=uuid.uuid4(),
        code=code,
        name=name or code,
        data_scope=data_scope,
        parent_id=parent_id,
    )


def make_permission(
    code: str,
    name: str | None = None,
    *,
    type: str = "button",
    sort_order: int = 0,
    parent_id: uuid.UUID | None = None,
) -> PermissionEntity:
    return PermissionEntity(
        id=uuid.uuid4(),
        code=code,
        name=name or code,
        type=type,
        sort_order=sort_order,
        parent_id=parent_id,
    )


def make_department(
    name: str,
    code: str,
    *,
    id: uuid.UUID | None = None,
    parent_id: uuid.UUID | None = None,
    path: str | None = None,
    sort_order: int = 0,
) -> DepartmentEntity:
    department_id = id or uuid.uuid4()
    return DepartmentEntity(
        id=department_id,
        name=name,
        code=code,
        parent_id=parent_id,
        path=path or f"/{department_id}/",
        sort_order=sort_order,
    )


def make_item(
    title: str,
    owner_id: uuid.UUID,
    *,
    department_id: uuid.UUID | None = None,
) -> ItemEntity:
    return ItemEntity(
        id=uuid.uuid4(),
        title=title,
        owner_id=owner_id,
        department_id=department_id,
    )
