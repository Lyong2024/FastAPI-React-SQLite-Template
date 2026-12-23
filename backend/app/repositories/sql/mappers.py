"""ORM Row ↔ 领域实体双向映射（纯函数，无会话状态；§3.6）。

约定：
- `to_entity(row)`：持久层行 → 冻结领域实体（只读快照）。
- `from_entity(entity)`：新建 Row（含主键与 created_at；列默认值不再触发）。
- `apply_entity(row, entity)`：把实体字段写回既有 Row（主键 `id` 不变，
  供 save 路径使用）。
"""

from __future__ import annotations

from app.domain.entities import (
    DepartmentEntity,
    ItemEntity,
    PermissionEntity,
    RoleEntity,
    UserEntity,
)
from app.persistence.sql.tables import (
    DepartmentRow,
    ItemRow,
    PermissionRow,
    RoleRow,
    UserRow,
)


def user_to_entity(row: UserRow) -> UserEntity:
    return UserEntity(
        id=row.id,
        email=row.email,
        hashed_password=row.hashed_password,
        is_active=row.is_active,
        is_superuser=row.is_superuser,
        full_name=row.full_name,
        department_id=row.department_id,
        token_version=row.token_version,
        created_at=row.created_at,
    )


def user_from_entity(entity: UserEntity) -> UserRow:
    return UserRow(
        id=entity.id,
        email=entity.email,
        hashed_password=entity.hashed_password,
        is_active=entity.is_active,
        is_superuser=entity.is_superuser,
        full_name=entity.full_name,
        department_id=entity.department_id,
        token_version=entity.token_version,
        created_at=entity.created_at,
    )


def user_apply_entity(row: UserRow, entity: UserEntity) -> None:
    row.email = entity.email
    row.hashed_password = entity.hashed_password
    row.is_active = entity.is_active
    row.is_superuser = entity.is_superuser
    row.full_name = entity.full_name
    row.department_id = entity.department_id
    row.token_version = entity.token_version
    row.created_at = entity.created_at


def role_to_entity(row: RoleRow) -> RoleEntity:
    return RoleEntity(
        id=row.id,
        code=row.code,
        name=row.name,
        description=row.description,
        data_scope=row.data_scope,
        parent_id=row.parent_id,
        is_system=row.is_system,
        is_active=row.is_active,
        created_at=row.created_at,
    )


def role_from_entity(entity: RoleEntity) -> RoleRow:
    return RoleRow(
        id=entity.id,
        code=entity.code,
        name=entity.name,
        description=entity.description,
        data_scope=entity.data_scope,
        parent_id=entity.parent_id,
        is_system=entity.is_system,
        is_active=entity.is_active,
        created_at=entity.created_at,
    )


def role_apply_entity(row: RoleRow, entity: RoleEntity) -> None:
    row.code = entity.code
    row.name = entity.name
    row.description = entity.description
    row.data_scope = entity.data_scope
    row.parent_id = entity.parent_id
    row.is_system = entity.is_system
    row.is_active = entity.is_active
    row.created_at = entity.created_at


def permission_to_entity(row: PermissionRow) -> PermissionEntity:
    return PermissionEntity(
        id=row.id,
        code=row.code,
        name=row.name,
        type=row.type,
        parent_id=row.parent_id,
        sort_order=row.sort_order,
        path=row.path,
        component=row.component,
        icon=row.icon,
        description=row.description,
        is_visible=row.is_visible,
        is_system=row.is_system,
        created_at=row.created_at,
    )


def permission_from_entity(entity: PermissionEntity) -> PermissionRow:
    return PermissionRow(
        id=entity.id,
        code=entity.code,
        name=entity.name,
        type=entity.type,
        parent_id=entity.parent_id,
        sort_order=entity.sort_order,
        path=entity.path,
        component=entity.component,
        icon=entity.icon,
        description=entity.description,
        is_visible=entity.is_visible,
        is_system=entity.is_system,
        created_at=entity.created_at,
    )


def permission_apply_entity(row: PermissionRow, entity: PermissionEntity) -> None:
    row.code = entity.code
    row.name = entity.name
    row.type = entity.type
    row.parent_id = entity.parent_id
    row.sort_order = entity.sort_order
    row.path = entity.path
    row.component = entity.component
    row.icon = entity.icon
    row.description = entity.description
    row.is_visible = entity.is_visible
    row.is_system = entity.is_system
    row.created_at = entity.created_at


def department_to_entity(row: DepartmentRow) -> DepartmentEntity:
    return DepartmentEntity(
        id=row.id,
        name=row.name,
        code=row.code,
        parent_id=row.parent_id,
        path=row.path,
        sort_order=row.sort_order,
        is_active=row.is_active,
        created_at=row.created_at,
    )


def department_from_entity(entity: DepartmentEntity) -> DepartmentRow:
    if entity.path is None:
        raise ValueError("department.path 列为 NOT NULL：实体必须携带物化路径")
    return DepartmentRow(
        id=entity.id,
        name=entity.name,
        code=entity.code,
        parent_id=entity.parent_id,
        path=entity.path,
        sort_order=entity.sort_order,
        is_active=entity.is_active,
        created_at=entity.created_at,
    )


def department_apply_entity(row: DepartmentRow, entity: DepartmentEntity) -> None:
    if entity.path is None:
        raise ValueError("department.path 列为 NOT NULL：实体必须携带物化路径")
    row.name = entity.name
    row.code = entity.code
    row.parent_id = entity.parent_id
    row.path = entity.path
    row.sort_order = entity.sort_order
    row.is_active = entity.is_active
    row.created_at = entity.created_at


def item_to_entity(row: ItemRow) -> ItemEntity:
    return ItemEntity(
        id=row.id,
        title=row.title,
        owner_id=row.owner_id,
        description=row.description,
        department_id=row.department_id,
        created_at=row.created_at,
    )


def item_from_entity(entity: ItemEntity) -> ItemRow:
    return ItemRow(
        id=entity.id,
        title=entity.title,
        owner_id=entity.owner_id,
        description=entity.description,
        department_id=entity.department_id,
        created_at=entity.created_at,
    )


def item_apply_entity(row: ItemRow, entity: ItemEntity) -> None:
    row.title = entity.title
    row.description = entity.description
    row.owner_id = entity.owner_id
    row.department_id = entity.department_id
    row.created_at = entity.created_at
