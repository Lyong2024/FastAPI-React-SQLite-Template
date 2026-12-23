"""`UserRepository` 协议的 SQLAlchemy 实现（§3.6）。

写操作一律 `flush()`（事务由 UoW/seed 提交）；`q` 模糊匹配用 LIKE
（email/full_name，端口协议明确允许的必要 LIKE）。
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.domain.entities import RoleEntity, UserEntity
from app.persistence.sql.tables import RoleRow, UserRoleRow, UserRow
from app.repositories.sql.mappers import (
    role_to_entity,
    user_apply_entity,
    user_from_entity,
    user_to_entity,
)

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_UserList = list[UserEntity]
_RoleList = list[RoleEntity]
_UUIDList = list[UUID]


class SqlUserRepository:
    """user 表及 user_role 关联的数据访问。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: UUID) -> UserEntity | None:
        row = self._session.get(UserRow, user_id)
        return user_to_entity(row) if row is not None else None

    def get_by_email(self, email: str) -> UserEntity | None:
        stmt = select(UserRow).where(UserRow.email == email)
        row = self._session.scalars(stmt).one_or_none()
        return user_to_entity(row) if row is not None else None

    def list(
        self,
        *,
        skip: int,
        limit: int,
        q: str | None = None,
        department_id: UUID | None = None,
    ) -> tuple[_UserList, int]:
        stmt = select(UserRow)
        if q:
            pattern = f"%{q}%"
            stmt = stmt.where(
                or_(UserRow.email.ilike(pattern), UserRow.full_name.ilike(pattern))
            )
        if department_id is not None:
            stmt = stmt.where(UserRow.department_id == department_id)
        total = self._session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = self._session.scalars(
            stmt.order_by(UserRow.id).offset(skip).limit(limit)
        ).all()
        return [user_to_entity(row) for row in rows], int(total or 0)

    def add(self, user: UserEntity) -> UserEntity:
        row = user_from_entity(user)
        self._session.add(row)
        self._session.flush()
        return user_to_entity(row)

    def save(self, user: UserEntity) -> UserEntity:
        row = self._session.get(UserRow, user.id)
        if row is None:
            raise ValueError(f"user not found: {user.id}")
        user_apply_entity(row, user)
        self._session.flush()
        return user_to_entity(row)

    def delete(self, user_id: UUID) -> None:
        row = self._session.get(UserRow, user_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()

    def get_roles(self, user_id: UUID) -> _RoleList:
        stmt = (
            select(RoleRow)
            .join(UserRoleRow, UserRoleRow.role_id == RoleRow.id)
            .where(UserRoleRow.user_id == user_id)
            .order_by(RoleRow.code)
        )
        return [role_to_entity(row) for row in self._session.scalars(stmt).all()]

    def get_role_ids(self, user_id: UUID) -> _UUIDList:
        stmt = select(UserRoleRow.role_id).where(UserRoleRow.user_id == user_id)
        return list(self._session.scalars(stmt).all())

    def set_roles(self, user_id: UUID, role_ids: Sequence[UUID]) -> None:
        """全量替换用户角色（去重保序；删除旧关联后插入新关联）。"""
        unique_ids: list[UUID] = []
        seen: set[UUID] = set()
        for role_id in role_ids:
            if role_id not in seen:
                seen.add(role_id)
                unique_ids.append(role_id)
        existing_ids: set[UUID] = set(self.get_role_ids(user_id))
        removed_ids = existing_ids - seen
        if removed_ids:
            self._session.execute(
                delete(UserRoleRow).where(
                    UserRoleRow.user_id == user_id,
                    UserRoleRow.role_id.in_(removed_ids),
                )
            )
        for role_id in unique_ids:
            if role_id not in existing_ids:
                self._session.add(UserRoleRow(user_id=user_id, role_id=role_id))
        self._session.flush()
