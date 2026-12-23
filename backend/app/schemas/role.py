"""角色 DTO。

对应规划文档 §6.1 roles 端点与 §4.2 长度约束（code≤64、name≤100、description≤255）：
- `RoleUpdate` 全字段可选；`parent_id` 传 `null` 表示清除父级（服务层配合
  `exclude_unset` 区分「未传」与「传 null」）。
- `RoleDetail` 在 `RolePublic` 基础上附权限/部门/有效权限 id 集合（§6.1 GET/POST /roles/）。
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RoleCreate(BaseModel):
    code: str = Field(max_length=64)
    name: str = Field(max_length=100)
    description: str | None = Field(default=None, max_length=255)
    data_scope: str = "SELF"
    parent_id: UUID | None = None
    permission_ids: list[UUID] | None = None
    department_ids: list[UUID] | None = None


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    data_scope: str | None = None
    parent_id: UUID | None = None
    is_active: bool | None = None


class RolePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    description: str | None = None
    data_scope: str
    parent_id: UUID | None = None
    is_system: bool
    is_active: bool
    created_at: datetime | None = None


class RoleDetail(RolePublic):
    permission_ids: list[UUID]
    department_ids: list[UUID]
    effective_permission_ids: list[UUID]


class RolesPublic(BaseModel):
    data: list[RolePublic]
    count: int


class RoleBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str


class RolePermissionsPublic(BaseModel):
    role_id: UUID
    permission_ids: list[UUID]
    effective_permission_ids: list[UUID]


class RolePermissionsUpdate(BaseModel):
    permission_ids: list[UUID]


class RoleDataScopeUpdate(BaseModel):
    data_scope: str
    department_ids: list[UUID] = Field(default_factory=list)
