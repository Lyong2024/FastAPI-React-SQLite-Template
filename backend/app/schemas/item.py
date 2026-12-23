"""条目（Items）DTO。

对应规划文档 §6.1/§6.2/§8.2：与模板旧 DTO 完全兼容；
`ItemPublic` 按 §4.2/§6.2 增量新增可选字段 `department_id`（创建时自动取 owner 部门）。
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ItemBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


class ItemCreate(ItemBase):
    pass


class ItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


class ItemPublic(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner_id: UUID
    department_id: UUID | None = None
    created_at: datetime | None = None


class ItemsPublic(BaseModel):
    data: list[ItemPublic]
    count: int
