"""用户 DTO。

对应规划文档 §6.1/§6.2/§8.2：
- 字段名/类型/可空性/默认值与模板 `app/models.py` 旧 DTO 完全兼容；
  仅按 §6.2 增量新增可选字段 `department_id`。
- `UserUpdate` 与模板一致为独立模型（全字段可选，含 `email`），不继承 `UserBase`，
  保证部分更新语义（模板 `model_dump(exclude_unset=True)`）不被破坏。
- `UserUpdateMe` 保持模板字段（`full_name`/`email`），按 §5.2 防提权**不新增**
  `is_superuser`/`is_active`/`department_id`/角色字段。
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr = Field(max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)
    department_id: UUID | None = None


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    department_id: UUID | None = None


class UserUpdateMe(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UserRegister(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class UpdatePassword(BaseModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserPublic(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime | None = None


class UsersPublic(BaseModel):
    data: list[UserPublic]
    count: int


class UserRoleBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str


class UserRolesPublic(BaseModel):
    user_id: UUID
    roles: list[UserRoleBrief]


class UserRolesUpdate(BaseModel):
    role_ids: list[UUID]
