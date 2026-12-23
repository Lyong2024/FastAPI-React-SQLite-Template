"""条目服务：行级数据范围过滤（规划文档 §4.6/§6.1/§6.2）。

- ``list_items``：解析用户 ``DataScopeFilter`` 后交给仓储按 OR 语义过滤。
- ``get_item``/``update_item``/``delete_item``：先取行（404 ``Item not found``），
  存在但不在数据范围内 → 403 ``Not enough permissions``（与模板旧文案逐字一致）。
"""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.core.exceptions import ForbiddenError, NotFoundError
from app.domain.data_scope import item_in_scope, resolve_data_scope
from app.domain.entities import ItemEntity, UserEntity
from app.repositories.ports import UnitOfWork
from app.schemas.item import ItemCreate, ItemUpdate


def list_items(
    uow: UnitOfWork, user: UserEntity, *, skip: int, limit: int
) -> tuple[list[ItemEntity], int]:
    """分页列出当前用户数据范围内的条目。"""
    active_roles = [role for role in uow.users.get_roles(user.id) if role.is_active]
    scope = resolve_data_scope(
        user,
        active_roles,
        lambda role_id: uow.roles.get_department_ids(role_id),
        lambda dept_id: uow.departments.descendant_ids(dept_id),
    )
    return uow.items.list(
        scope=scope,
        viewer_id=user.id,
        skip=skip,
        limit=limit,
        is_superuser=user.is_superuser,
    )


def _resolve_item_in_scope(uow: UnitOfWork, user: UserEntity, item: ItemEntity) -> bool:
    """判断条目是否落在用户数据范围内（与 list 使用同一解析逻辑）。"""
    active_roles = [role for role in uow.users.get_roles(user.id) if role.is_active]
    scope = resolve_data_scope(
        user,
        active_roles,
        lambda role_id: uow.roles.get_department_ids(role_id),
        lambda dept_id: uow.departments.descendant_ids(dept_id),
    )
    return item_in_scope(scope, item, user.id)


def get_item(uow: UnitOfWork, user: UserEntity, item_id: UUID) -> ItemEntity:
    """读取条目；无 → 404，不在范围 → 403。"""
    item = uow.items.get(item_id)
    if item is None:
        raise NotFoundError("Item not found")
    if not _resolve_item_in_scope(uow, user, item):
        raise ForbiddenError("Not enough permissions")
    return item


def create_item(uow: UnitOfWork, user: UserEntity, dto: ItemCreate) -> ItemEntity:
    """创建条目；``department_id`` 自动取 owner 当前部门（§6.2）。"""
    item = ItemEntity(
        id=uuid4(),
        title=dto.title,
        owner_id=user.id,
        created_at=datetime.now(UTC),
        description=dto.description,
        department_id=user.department_id,
    )
    item = uow.items.add(item)
    uow.commit()
    return item


def update_item(
    uow: UnitOfWork, user: UserEntity, item_id: UUID, dto: ItemUpdate
) -> ItemEntity:
    """更新条目（先做 404/403 范围校验）。"""
    item = get_item(uow, user, item_id)
    updated = replace(item, **dto.model_dump(exclude_unset=True))
    uow.items.save(updated)
    uow.commit()
    return updated


def delete_item(uow: UnitOfWork, user: UserEntity, item_id: UUID) -> None:
    """删除条目（先做 404/403 范围校验）。"""
    item = get_item(uow, user, item_id)
    uow.items.delete(item.id)
    uow.commit()
