"""部门 DTO。

对应规划文档 §6.1 departments 端点与 §4.2：
- 长度约束按表定义（name≤100、code≤64）。
- `DepartmentUpdate.parent_id` 传 `null` 表示移至根（§6.1 PATCH /departments/{id}）。
- `DepartmentNode` 为递归树节点（`children` 默认空列表）。
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DepartmentCreate(BaseModel):
    name: str = Field(max_length=100)
    code: str = Field(max_length=64)
    parent_id: UUID | None = None
    sort_order: int = 0


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    parent_id: UUID | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class DepartmentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str
    parent_id: UUID | None = None
    path: str
    sort_order: int
    is_active: bool
    created_at: datetime | None = None


class DepartmentNode(DepartmentPublic):
    children: list[DepartmentNode] = Field(default_factory=list)


class DepartmentsPublic(BaseModel):
    data: list[DepartmentPublic]
    count: int


class DepartmentTreePublic(BaseModel):
    data: list[DepartmentNode]
