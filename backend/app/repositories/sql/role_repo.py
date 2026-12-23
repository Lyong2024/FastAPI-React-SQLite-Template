"""`RoleRepository` 协议的 SQLAlchemy 实现（§3.6）。

写操作一律 `flush()`；`get_permission_codes_for_roles` 一次性批量取码
（端口文档推荐路径，避免逐角色循环查询）。
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.domain.entities import RoleEntity
from app.persistence.sql.tables import (
    PermissionRow,
    RoleDepartmentRow,
    RolePermissionRow,
    RoleRow,
    UserRoleRow,
)
from app.repositories.sql.mappers import (
    role_apply_entity,
    role_from_entity,
    role_to_entity,
)

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_RoleList = list[RoleEntity]
_UUIDList = list[UUID]


class SqlRoleRepository:
    """role 表及 role_permission / role_department / user_role 关联的数据访问。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, role_id: UUID) -> RoleEntity | None:
        row = self._session.get(RoleRow, role_id)
        return role_to_entity(row) if row is not None else None

    def get_by_code(self, code: str) -> RoleEntity | None:
        stmt = select(RoleRow).where(RoleRow.code == code)
        row = self._session.scalars(stmt).one_or_none()
        return role_to_entity(row) if row is not None else None

    def list(
        self, *, skip: int, limit: int, q: str | None = None
    ) -> tuple[_RoleList, int]:
        stmt = select(RoleRow)
        if q:
            pattern = f"%{q}%"
            stmt = stmt.where(
                or_(RoleRow.code.ilike(pattern), RoleRow.name.ilike(pattern))
            )
        total = self._session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = self._session.scalars(
            stmt.order_by(RoleRow.code).offset(skip).limit(limit)
        ).all()
        return [role_to_entity(row) for row in rows], int(total or 0)

    def add(self, role: RoleEntity) -> RoleEntity:
        row = role_from_entity(role)
        self._session.add(row)
        self._session.flush()
        return role_to_entity(row)

    def save(self, role: RoleEntity) -> RoleEntity:
        row = self._session.get(RoleRow, role.id)
        if row is None:
            raise ValueError(f"role not found: {role.id}")
        role_apply_entity(row, role)
        self._session.flush()
        return role_to_entity(row)

    def delete(self, role_id: UUID) -> None:
        row = self._session.get(RoleRow, role_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()

    def get_permission_ids(self, role_id: UUID) -> _UUIDList:
        stmt = select(RolePermissionRow.permission_id).where(
            RolePermissionRow.role_id == role_id
        )
        return list(self._session.scalars(stmt).all())

    def set_permissions(self, role_id: UUID, permission_ids: Sequence[UUID]) -> None:
        """全量替换角色权限（去重保序；删除旧关联后插入新关联）。"""
        unique_ids: list[UUID] = []
        seen: set[UUID] = set()
        for permission_id in permission_ids:
            if permission_id not in seen:
                seen.add(permission_id)
                unique_ids.append(permission_id)
        existing_ids: set[UUID] = set(self.get_permission_ids(role_id))
        removed_ids = existing_ids - seen
        if removed_ids:
            self._session.execute(
                delete(RolePermissionRow).where(
                    RolePermissionRow.role_id == role_id,
                    RolePermissionRow.permission_id.in_(removed_ids),
                )
            )
        for permission_id in unique_ids:
            if permission_id not in existing_ids:
                self._session.add(
                    RolePermissionRow(role_id=role_id, permission_id=permission_id)
                )
        self._session.flush()

    def get_department_ids(self, role_id: UUID) -> _UUIDList:
        stmt = select(RoleDepartmentRow.department_id).where(
            RoleDepartmentRow.role_id == role_id
        )
        return list(self._session.scalars(stmt).all())

    def set_departments(self, role_id: UUID, department_ids: Sequence[UUID]) -> None:
        """全量替换角色自定义部门集合（CUSTOM 数据范围）。"""
        unique_ids: list[UUID] = []
        seen: set[UUID] = set()
        for department_id in department_ids:
            if department_id not in seen:
                seen.add(department_id)
                unique_ids.append(department_id)
        existing_ids: set[UUID] = set(self.get_department_ids(role_id))
        removed_ids = existing_ids - seen
        if removed_ids:
            self._session.execute(
                delete(RoleDepartmentRow).where(
                    RoleDepartmentRow.role_id == role_id,
                    RoleDepartmentRow.department_id.in_(removed_ids),
                )
            )
        for department_id in unique_ids:
            if department_id not in existing_ids:
                self._session.add(
                    RoleDepartmentRow(role_id=role_id, department_id=department_id)
                )
        self._session.flush()

    def list_children(self, role_id: UUID) -> _RoleList:
        stmt = (
            select(RoleRow).where(RoleRow.parent_id == role_id).order_by(RoleRow.code)
        )
        return [role_to_entity(row) for row in self._session.scalars(stmt).all()]

    def count_users(self, role_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(UserRoleRow)
            .where(UserRoleRow.role_id == role_id)
        )
        return int(self._session.scalar(stmt) or 0)

    def get_permission_codes_for_roles(self, role_ids: Sequence[UUID]) -> set[str]:
        if not role_ids:
            return set()
        stmt = (
            select(PermissionRow.code)
            .join(
                RolePermissionRow,
                RolePermissionRow.permission_id == PermissionRow.id,
            )
            .where(RolePermissionRow.role_id.in_(role_ids))
        )
        return set(self._session.scalars(stmt).all())
