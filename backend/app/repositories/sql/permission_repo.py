"""`PermissionRepository` 协议的 SQLAlchemy 实现（§3.6）。

`list()` 按 `(sort_order, created_at)` 升序（§4.3 目录顺序）；写操作仅
`flush()`。delete 依赖 permission.parent_id 的 RESTRICT 外键保护子节点
（服务层先 `count_children` 校验）。
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities import PermissionEntity
from app.persistence.sql.tables import PermissionRow
from app.repositories.sql.mappers import (
    permission_apply_entity,
    permission_from_entity,
    permission_to_entity,
)

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_PermissionList = list[PermissionEntity]


class SqlPermissionRepository:
    """permission 表（权限树节点）的数据访问。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, permission_id: UUID) -> PermissionEntity | None:
        row = self._session.get(PermissionRow, permission_id)
        return permission_to_entity(row) if row is not None else None

    def get_by_code(self, code: str) -> PermissionEntity | None:
        stmt = select(PermissionRow).where(PermissionRow.code == code)
        row = self._session.scalars(stmt).one_or_none()
        return permission_to_entity(row) if row is not None else None

    def list(self) -> _PermissionList:
        stmt = select(PermissionRow).order_by(
            PermissionRow.sort_order, PermissionRow.created_at
        )
        return [permission_to_entity(row) for row in self._session.scalars(stmt).all()]

    def add(self, permission: PermissionEntity) -> PermissionEntity:
        row = permission_from_entity(permission)
        self._session.add(row)
        self._session.flush()
        return permission_to_entity(row)

    def save(self, permission: PermissionEntity) -> PermissionEntity:
        row = self._session.get(PermissionRow, permission.id)
        if row is None:
            raise ValueError(f"permission not found: {permission.id}")
        permission_apply_entity(row, permission)
        self._session.flush()
        return permission_to_entity(row)

    def delete(self, permission_id: UUID) -> None:
        row = self._session.get(PermissionRow, permission_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()

    def list_children(self, permission_id: UUID) -> _PermissionList:
        stmt = (
            select(PermissionRow)
            .where(PermissionRow.parent_id == permission_id)
            .order_by(PermissionRow.sort_order, PermissionRow.created_at)
        )
        return [permission_to_entity(row) for row in self._session.scalars(stmt).all()]

    def count_children(self, permission_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(PermissionRow)
            .where(PermissionRow.parent_id == permission_id)
        )
        return int(self._session.scalar(stmt) or 0)
