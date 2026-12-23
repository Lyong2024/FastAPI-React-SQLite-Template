"""权限 DTO。

对应规划文档 §6.1 permissions 端点与 §4.2/§4.3：
- 长度约束按表定义（code≤100、name≤100、path/component≤255、icon≤100、description≤255）。
- `PermissionUpdate` 结构字段（code/type/parent_id）亦为可选：仅自定义权限允许修改，
  系统权限的结构校验由服务层执行（§6.1 PATCH /permissions/{id} → 400 文案）。
- `PermissionNode` 为递归树节点（`children` 默认空列表）。
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PermissionCreate(BaseModel):
    code: str = Field(max_length=100)
    name: str = Field(max_length=100)
    type: str
    parent_id: UUID | None = None
    sort_order: int = 0
    path: str | None = Field(default=None, max_length=255)
    component: str | None = Field(default=None, max_length=255)
    icon: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    is_visible: bool = True


class PermissionUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=100)
    type: str | None = None
    parent_id: UUID | None = None
    sort_order: int | None = None
    path: str | None = Field(default=None, max_length=255)
    component: str | None = Field(default=None, max_length=255)
    icon: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    is_visible: bool | None = None


class PermissionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    type: str
    parent_id: UUID | None = None
    sort_order: int
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    description: str | None = None
    is_visible: bool
    is_system: bool
    created_at: datetime | None = None


class PermissionNode(PermissionPublic):
    children: list[PermissionNode] = Field(default_factory=list)


class PermissionsPublic(BaseModel):
    data: list[PermissionPublic]
    count: int


class PermissionTreePublic(BaseModel):
    data: list[PermissionNode]
