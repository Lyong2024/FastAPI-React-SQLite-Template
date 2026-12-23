"""领域实体（对应规划文档 §4.2 表结构；纯数据，无 ORM 依赖）。"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class UserEntity:
    """用户实体（user 表）。"""

    id: UUID
    email: str
    hashed_password: str
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = None
    department_id: UUID | None = None
    token_version: int = 0
    created_at: datetime | None = None


@dataclass(frozen=True)
class RoleEntity:
    """角色实体（role 表）。

    `data_scope` 存枚举字符串（ALL/DEPT_AND_BELOW/DEPT/SELF/CUSTOM，见 data_scope.DataScope）；
    `parent_id` 单父链实现 RBAC1 继承；`is_system` 内置角色保护；`is_active=false` 不参与计算。
    """

    id: UUID
    code: str
    name: str
    description: str | None = None
    data_scope: str = "SELF"
    parent_id: UUID | None = None
    is_system: bool = False
    is_active: bool = True
    created_at: datetime | None = None


@dataclass(frozen=True)
class PermissionEntity:
    """权限实体（permission 表，树形节点）。

    `type` 存 directory/menu/button（见 permissions_catalog.PermissionType）；
    `code` 为鉴权唯一标识；结构字段（code/type/parent_id）与展示字段分离。
    """

    id: UUID
    code: str
    name: str
    type: str = "button"
    parent_id: UUID | None = None
    sort_order: int = 0
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    description: str | None = None
    is_visible: bool = True
    is_system: bool = False
    created_at: datetime | None = None


@dataclass(frozen=True)
class DepartmentEntity:
    """部门实体（department 表，树形组织）。

    `path` 为物化路径 `/{root_id}/{...}/{self_id}/`，支撑「本部门及以下」前缀查询。
    """

    id: UUID
    name: str
    code: str
    parent_id: UUID | None = None
    path: str | None = None
    sort_order: int = 0
    is_active: bool = True
    created_at: datetime | None = None


@dataclass(frozen=True)
class ItemEntity:
    """条目实体（item 表，模板原表 + department_id）。"""

    id: UUID
    title: str
    owner_id: UUID
    description: str | None = None
    department_id: UUID | None = None
    created_at: datetime | None = None
