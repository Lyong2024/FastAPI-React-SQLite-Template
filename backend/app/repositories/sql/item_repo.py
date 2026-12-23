"""`ItemRepository` 协议的 SQLAlchemy 实现（§3.6/§4.6 行级数据过滤）。

`list` 过滤语义（与 `domain.data_scope.item_in_scope` 一致的 SQL 表达）：
- `is_superuser` 或 `scope.allow_all` → 不过滤；
- 否则 `department_id IN scope.department_ids` OR
  `owner_id == viewer_id`（仅 `include_self` 且 viewer 非空时并入）；
- 两个条件都为空 → 恒假过滤，直接返回 `([], 0)`。
count 与列表使用同一过滤表达式（子查询计数），保证分页一致。
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.domain.data_scope import DataScopeFilter
from app.domain.entities import ItemEntity
from app.persistence.sql.tables import ItemRow
from app.repositories.sql.mappers import (
    item_apply_entity,
    item_from_entity,
    item_to_entity,
)

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_ItemList = list[ItemEntity]


class SqlItemRepository:
    """item 表的数据访问（行级数据范围过滤在 SQL 侧构造）。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, item_id: UUID) -> ItemEntity | None:
        row = self._session.get(ItemRow, item_id)
        return item_to_entity(row) if row is not None else None

    def list(
        self,
        *,
        scope: DataScopeFilter,
        viewer_id: UUID | None,
        skip: int,
        limit: int,
        is_superuser: bool,
    ) -> tuple[_ItemList, int]:
        if is_superuser or scope.allow_all:
            stmt = select(ItemRow)
        else:
            conditions: list[ColumnElement[bool]] = []
            if scope.department_ids:
                conditions.append(ItemRow.department_id.in_(scope.department_ids))
            if scope.include_self and viewer_id is not None:
                conditions.append(ItemRow.owner_id == viewer_id)
            if not conditions:
                return [], 0
            stmt = select(ItemRow).where(or_(*conditions))
        total = self._session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = self._session.scalars(
            stmt.order_by(ItemRow.created_at, ItemRow.id).offset(skip).limit(limit)
        ).all()
        return [item_to_entity(row) for row in rows], int(total or 0)

    def add(self, item: ItemEntity) -> ItemEntity:
        row = item_from_entity(item)
        self._session.add(row)
        self._session.flush()
        return item_to_entity(row)

    def save(self, item: ItemEntity) -> ItemEntity:
        row = self._session.get(ItemRow, item.id)
        if row is None:
            raise ValueError(f"item not found: {item.id}")
        item_apply_entity(row, item)
        self._session.flush()
        return item_to_entity(row)

    def delete(self, item_id: UUID) -> None:
        row = self._session.get(ItemRow, item_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()

    def count_by_department(self, department_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ItemRow)
            .where(ItemRow.department_id == department_id)
        )
        return int(self._session.scalar(stmt) or 0)
