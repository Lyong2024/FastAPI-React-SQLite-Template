"""条目路由：行级数据范围过滤（规划文档 §6.1/§4.6）。"""

import uuid
from typing import Any

from fastapi import APIRouter

from app.api.deps import CurrentUser, UowDep
from app.schemas.common import Message
from app.schemas.item import ItemCreate, ItemPublic, ItemsPublic, ItemUpdate
from app.services import item_service

router = APIRouter(prefix="/items", tags=["items"])


@router.get("/", response_model=ItemsPublic)
def read_items(
    uow: UowDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
) -> Any:
    """
    Retrieve items.
    """
    items, count = item_service.list_items(uow, current_user, skip=skip, limit=limit)
    items_public = [ItemPublic.model_validate(item) for item in items]
    return ItemsPublic(data=items_public, count=count)


@router.get("/{id}", response_model=ItemPublic)
def read_item(uow: UowDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get item by ID.
    """
    return item_service.get_item(uow, current_user, id)


@router.post("/", response_model=ItemPublic)
def create_item(*, uow: UowDep, current_user: CurrentUser, item_in: ItemCreate) -> Any:
    """
    Create new item.
    """
    return item_service.create_item(uow, current_user, item_in)


@router.put("/{id}", response_model=ItemPublic)
def update_item(
    *,
    uow: UowDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    item_in: ItemUpdate,
) -> Any:
    """
    Update an item.
    """
    return item_service.update_item(uow, current_user, id, item_in)


@router.delete("/{id}")
def delete_item(uow: UowDep, current_user: CurrentUser, id: uuid.UUID) -> Message:
    """
    Delete an item.
    """
    item_service.delete_item(uow, current_user, id)
    return Message(message="Item deleted successfully")
