"""RBAC 聚合 DTO。

对应规划文档 §6.1 rbac 端点：`GET /rbac/me` 是前端动态菜单与按钮鉴权的唯一数据源
（§9.3）；`DataScopePublic` 与 `domain/data_scope.py` 的 `DataScopeFilter` 字段一一对应
（§4.6/§15.3）；`MenuNode` 结构与 `domain/rbac_policy.py` 菜单树输出一致（§4.3）。
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.role import RoleBrief
from app.schemas.user import UserPublic


class DataScopePublic(BaseModel):
    allow_all: bool
    department_ids: list[UUID]
    include_self: bool


class MenuNode(BaseModel):
    code: str
    name: str
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    sort_order: int = 0
    children: list[MenuNode] = Field(default_factory=list)


class MeAccessPublic(BaseModel):
    user: UserPublic
    roles: list[RoleBrief]
    permissions: list[str]
    data_scope: DataScopePublic
    menus: list[MenuNode]
