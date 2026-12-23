"""Repository 端口（Protocol）与 UnitOfWork 契约。

对应规划文档 §3.6：只依赖 `app.domain.entities` 与 `app.domain.data_scope`，
不导入 sqlalchemy/sqlmodel；服务层（`app.services`）面向这些 Protocol 编程，
Wave 2 的 `repositories/sql/**` 提供具体实现（`SqlAlchemyUnitOfWork` 等）。

接口决策说明（供 S4 服务层与 S1/S2 知晓）：
- `RoleRepository.get_permission_codes_for_roles` 已提供：服务层计算有效权限时，
  可先沿父链闭包收集角色 id，再一次性批量取权限码（推荐，避免逐角色循环查询）；
  服务层也可选择 `get_permission_ids` + `PermissionRepository.get` 的循环路径，两者均合法。
- 按部门统计用户数统一由 `DepartmentRepository.count_users` 提供；
  `UserRepository` 不重复提供 `count_by_department`。
- 角色 code 列表可直接用 `UserRepository.get_roles`（`RoleEntity` 含 code），
  故不提供 `get_role_codes`。
- `set_roles(user_id, [])`（空序列）即清空全部角色，不另设 `clear_roles`。
"""

from __future__ import annotations

from collections.abc import Sequence
from types import TracebackType
from typing import Protocol, runtime_checkable
from uuid import UUID

from app.domain.data_scope import DataScopeFilter
from app.domain.entities import (
    DepartmentEntity,
    ItemEntity,
    PermissionEntity,
    RoleEntity,
    UserEntity,
)

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_UserList = list[UserEntity]
_RoleList = list[RoleEntity]
_PermissionList = list[PermissionEntity]
_DepartmentList = list[DepartmentEntity]
_ItemList = list[ItemEntity]
_UUIDList = list[UUID]


@runtime_checkable
class UserRepository(Protocol):
    """用户及其角色关联的数据访问。"""

    def get(self, user_id: UUID) -> UserEntity | None: ...

    def get_by_email(self, email: str) -> UserEntity | None: ...

    def list(
        self,
        *,
        skip: int,
        limit: int,
        q: str | None = None,
        department_id: UUID | None = None,
    ) -> tuple[_UserList, int]: ...

    def add(self, user: UserEntity) -> UserEntity: ...

    def save(self, user: UserEntity) -> UserEntity: ...

    def delete(self, user_id: UUID) -> None: ...

    def get_roles(self, user_id: UUID) -> _RoleList: ...

    def get_role_ids(self, user_id: UUID) -> _UUIDList: ...

    def set_roles(self, user_id: UUID, role_ids: Sequence[UUID]) -> None: ...


@runtime_checkable
class RoleRepository(Protocol):
    """角色、角色-权限、角色-部门与角色子级（防环校验用）的数据访问。"""

    def get(self, role_id: UUID) -> RoleEntity | None: ...

    def get_by_code(self, code: str) -> RoleEntity | None: ...

    def list(
        self, *, skip: int, limit: int, q: str | None = None
    ) -> tuple[_RoleList, int]: ...

    def add(self, role: RoleEntity) -> RoleEntity: ...

    def save(self, role: RoleEntity) -> RoleEntity: ...

    def delete(self, role_id: UUID) -> None: ...

    def get_permission_ids(self, role_id: UUID) -> _UUIDList: ...

    def set_permissions(
        self, role_id: UUID, permission_ids: Sequence[UUID]
    ) -> None: ...

    def get_department_ids(self, role_id: UUID) -> _UUIDList: ...

    def set_departments(
        self, role_id: UUID, department_ids: Sequence[UUID]
    ) -> None: ...

    def list_children(self, role_id: UUID) -> _RoleList: ...

    def count_users(self, role_id: UUID) -> int: ...

    def get_permission_codes_for_roles(self, role_ids: Sequence[UUID]) -> set[str]: ...


@runtime_checkable
class PermissionRepository(Protocol):
    """权限树节点的数据访问（list 按 sort_order, created_at 排序）。"""

    def get(self, permission_id: UUID) -> PermissionEntity | None: ...

    def get_by_code(self, code: str) -> PermissionEntity | None: ...

    def list(self) -> _PermissionList: ...

    def add(self, permission: PermissionEntity) -> PermissionEntity: ...

    def save(self, permission: PermissionEntity) -> PermissionEntity: ...

    def delete(self, permission_id: UUID) -> None: ...

    def list_children(self, permission_id: UUID) -> _PermissionList: ...

    def count_children(self, permission_id: UUID) -> int: ...


@runtime_checkable
class DepartmentRepository(Protocol):
    """部门树的数据访问（物化路径 path 支撑后代查询与子树重写）。"""

    def get(self, department_id: UUID) -> DepartmentEntity | None: ...

    def get_by_code(self, code: str) -> DepartmentEntity | None: ...

    def list(self) -> _DepartmentList: ...

    def add(self, department: DepartmentEntity) -> DepartmentEntity: ...

    def save(self, department: DepartmentEntity) -> DepartmentEntity: ...

    def delete(self, department_id: UUID) -> None: ...

    def list_children(self, department_id: UUID) -> _DepartmentList: ...

    def descendant_ids(self, department_id: UUID) -> _UUIDList: ...

    def count_users(self, department_id: UUID) -> int: ...

    def has_children(self, department_id: UUID) -> bool: ...

    def rewrite_subtree_paths(self, old_prefix: str, new_prefix: str) -> int: ...


@runtime_checkable
class ItemRepository(Protocol):
    """条目（Items）的数据访问。

    `list` 按 DataScopeFilter 构造行级过滤（§4.6 OR 语义）：
    `is_superuser` 或 `scope.allow_all` → 不过滤；否则
    `department_id ∈ scope.department_ids` OR `owner_id == viewer_id`
    （`viewer_id` 为当前查看者，供 `include_self` 行匹配；仅在
    `scope.include_self` 为真时参与过滤）。`department_ids` 为空且
    `include_self` 为假 → 恒假过滤（返回空列表与 0）。
    """

    def get(self, item_id: UUID) -> ItemEntity | None: ...

    def list(
        self,
        *,
        scope: DataScopeFilter,
        viewer_id: UUID | None,
        skip: int,
        limit: int,
        is_superuser: bool,
    ) -> tuple[_ItemList, int]: ...

    def add(self, item: ItemEntity) -> ItemEntity: ...

    def save(self, item: ItemEntity) -> ItemEntity: ...

    def delete(self, item_id: UUID) -> None: ...

    def count_by_department(self, department_id: UUID) -> int: ...


@runtime_checkable
class UnitOfWork(Protocol):
    """请求级工作单元：聚合各仓储；上下文异常退出时回滚（§3.6）。"""

    users: UserRepository
    roles: RoleRepository
    permissions: PermissionRepository
    departments: DepartmentRepository
    items: ItemRepository

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def flush(self) -> None: ...

    def close(self) -> None: ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...
