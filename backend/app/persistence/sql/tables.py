"""RBAC 表结构（对应规划文档 §4.2；SQLAlchemy 2.x 类型化 ORM）。

设计偏差（LEAD 已预批准）：不用 SQLModel `table=True`——实测 SQLModel 0.0.50
忽略 `metadata=` 参数，表会落入全局 `SQLModel.metadata` 与模板旧 `app/models.py`
冲突；故改用 `DeclarativeBase` + 独立 `MetaData(naming_convention=...)`。

通用约定（§4.2）：主键 `Uuid`（default uuid4）；时间列 UTC（应用层默认
`datetime.now(UTC)`）；枚举列 `String(20)`（D-03，不用 DB 原生 ENUM）；
所有 FK 列 `index=True`（复合主键内已覆盖者除外）。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    UUID as SA_UUID,
)
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
)
from sqlalchemy.types import TypeDecorator

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """RBAC 表基类：独立 MetaData + 命名规范（§3.5）。"""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UTCDateTime(TypeDecorator[datetime]):
    """UTC 感知时间列（§3.1：应用层统一 UTC-aware）。

    SQLite/MySQL 驱动回读为 naive datetime；绑定参数时归一化为 naive UTC
    wall time 存储，读取时补回 UTC 时区，保证实体 ↔ 行往返一致。
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(
        self, value: datetime | None, dialect: object
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(
        self, value: datetime | None, dialect: object
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


def get_datetime_utc() -> datetime:
    """UTC 当前时间（应用层默认值，跨库一致存储 UTC wall time）。"""
    return datetime.now(UTC)


class UserRow(Base):
    """user 表（模板原表 + department_id/token_version 两列）。"""

    __tablename__ = "user"

    id: Mapped[uuid.UUID] = mapped_column(SA_UUID, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID,
        ForeignKey("department.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=get_datetime_utc
    )


class RoleRow(Base):
    """role 表：内置角色保护 + 单父链继承（D-02）。"""

    __tablename__ = "role"

    id: Mapped[uuid.UUID] = mapped_column(SA_UUID, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    data_scope: Mapped[str] = mapped_column(String(20), nullable=False, default="SELF")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID,
        ForeignKey("role.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=get_datetime_utc
    )


class PermissionRow(Base):
    """permission 表：权限目录/菜单/按钮（§4.3 的 27 码存于此）。"""

    __tablename__ = "permission"

    id: Mapped[uuid.UUID] = mapped_column(SA_UUID, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(
        String(100), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID,
        ForeignKey("permission.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    component: Mapped[str | None] = mapped_column(String(255), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=get_datetime_utc
    )


class DepartmentRow(Base):
    """department 表：物化路径树（D-04，兼容 MySQL 5.7）。"""

    __tablename__ = "department"

    id: Mapped[uuid.UUID] = mapped_column(SA_UUID, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID,
        ForeignKey("department.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    path: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=get_datetime_utc
    )


class UserRoleRow(Base):
    """user_role 关联表：复合主键；删除用户/角色级联清理。"""

    __tablename__ = "user_role"

    user_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("role.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=get_datetime_utc
    )


class RolePermissionRow(Base):
    """role_permission 关联表：复合主键；permission_id 单列索引。"""

    __tablename__ = "role_permission"

    role_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("role.id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("permission.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class RoleDepartmentRow(Base):
    """role_department 关联表：复合主键（CUSTOM 数据范围部门集合）。"""

    __tablename__ = "role_department"

    role_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("role.id", ondelete="CASCADE"),
        primary_key=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("department.id", ondelete="CASCADE"),
        primary_key=True,
    )


class ItemRow(Base):
    """item 表（模板原表 + department_id 数据范围列）。"""

    __tablename__ = "item"

    id: Mapped[uuid.UUID] = mapped_column(SA_UUID, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        SA_UUID,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        SA_UUID,
        ForeignKey("department.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=get_datetime_utc
    )
