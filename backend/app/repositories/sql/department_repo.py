"""`DepartmentRepository` 协议的 SQLAlchemy 实现（§3.6；D-04 物化路径）。

`path` 形如 `/{root_id}/{...}/{self_id}/`（字符集仅 `/` 与 uuid 十六进制
及 `-`，不含 LIKE 通配符 `%`/`_`），故 `descendant_ids` 的前缀 LIKE 无需
转义。`rewrite_subtree_paths` 在事务内逐行 Python 重写（不使用 SQL 方言
字符串函数，兼容 MySQL 5.7），仅 `flush()` 不提交。
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities import DepartmentEntity
from app.persistence.sql.tables import DepartmentRow, UserRow
from app.repositories.sql.mappers import (
    department_apply_entity,
    department_from_entity,
    department_to_entity,
)

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_DepartmentList = list[DepartmentEntity]
_UUIDList = list[UUID]


class SqlDepartmentRepository:
    """department 表（物化路径树）的数据访问。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, department_id: UUID) -> DepartmentEntity | None:
        row = self._session.get(DepartmentRow, department_id)
        return department_to_entity(row) if row is not None else None

    def get_by_code(self, code: str) -> DepartmentEntity | None:
        stmt = select(DepartmentRow).where(DepartmentRow.code == code)
        row = self._session.scalars(stmt).one_or_none()
        return department_to_entity(row) if row is not None else None

    def list(self) -> _DepartmentList:
        stmt = select(DepartmentRow).order_by(
            DepartmentRow.sort_order, DepartmentRow.created_at
        )
        return [department_to_entity(row) for row in self._session.scalars(stmt).all()]

    def add(self, department: DepartmentEntity) -> DepartmentEntity:
        row = department_from_entity(department)
        self._session.add(row)
        self._session.flush()
        return department_to_entity(row)

    def save(self, department: DepartmentEntity) -> DepartmentEntity:
        row = self._session.get(DepartmentRow, department.id)
        if row is None:
            raise ValueError(f"department not found: {department.id}")
        department_apply_entity(row, department)
        self._session.flush()
        return department_to_entity(row)

    def delete(self, department_id: UUID) -> None:
        row = self._session.get(DepartmentRow, department_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()

    def list_children(self, department_id: UUID) -> _DepartmentList:
        stmt = (
            select(DepartmentRow)
            .where(DepartmentRow.parent_id == department_id)
            .order_by(DepartmentRow.sort_order, DepartmentRow.created_at)
        )
        return [department_to_entity(row) for row in self._session.scalars(stmt).all()]

    def descendant_ids(self, department_id: UUID) -> _UUIDList:
        """自身 + 全部后代的 id（物化路径前缀匹配，含自身）。"""
        row = self._session.get(DepartmentRow, department_id)
        if row is None or row.path is None:
            return []
        prefix = f"{row.path}%"
        stmt = select(DepartmentRow.id).where(DepartmentRow.path.like(prefix))
        return list(self._session.scalars(stmt).all())

    def count_users(self, department_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(UserRow)
            .where(UserRow.department_id == department_id)
        )
        return int(self._session.scalar(stmt) or 0)

    def has_children(self, department_id: UUID) -> bool:
        stmt = (
            select(func.count())
            .select_from(DepartmentRow)
            .where(DepartmentRow.parent_id == department_id)
        )
        return int(self._session.scalar(stmt) or 0) > 0

    def rewrite_subtree_paths(self, old_prefix: str, new_prefix: str) -> int:
        """子树路径批量重写（逐行 Python 重写后 flush），返回受影响行数。"""
        rows = self._session.scalars(
            select(DepartmentRow).where(DepartmentRow.path.like(f"{old_prefix}%"))
        ).all()
        count = 0
        for row in rows:
            if row.path is not None and row.path.startswith(old_prefix):
                row.path = new_prefix + row.path[len(old_prefix) :]
                count += 1
        self._session.flush()
        return count
