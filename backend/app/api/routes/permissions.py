"""权限路由：目录树与 CRUD（规划文档 §6.1；全部 superuser）。

`/permissions/tree` 必须先于 `/{permission_id}` 声明，避免路径参数遮蔽。
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import PermissionCacheDep, UowDep, require_permission
from app.core.exceptions import NotFoundError
from app.schemas.common import Message
from app.schemas.permission import (
    PermissionCreate,
    PermissionPublic,
    PermissionsPublic,
    PermissionTreePublic,
    PermissionUpdate,
)
from app.services import permission_service

router = APIRouter(prefix="/permissions", tags=["permissions"])

_READ = [Depends(require_permission("permission:read"))]
_CREATE = [Depends(require_permission("permission:create"))]
_UPDATE = [Depends(require_permission("permission:update"))]
_DELETE = [Depends(require_permission("permission:delete"))]


@router.get("/", dependencies=_READ, response_model=PermissionsPublic)
def read_permissions(uow: UowDep) -> Any:
    """
    Retrieve permissions (flat list).
    """
    permissions = permission_service.list_permissions(uow)
    return PermissionsPublic(
        data=[PermissionPublic.model_validate(p) for p in permissions],
        count=len(permissions),
    )


@router.get("/tree", dependencies=_READ, response_model=PermissionTreePublic)
def read_permission_tree(uow: UowDep) -> Any:
    """
    Retrieve the permission tree.
    """
    return PermissionTreePublic(data=permission_service.permission_tree(uow))


@router.get("/{permission_id}", dependencies=_READ, response_model=PermissionPublic)
def read_permission(permission_id: uuid.UUID, uow: UowDep) -> Any:
    """
    Get a specific permission by id.
    """
    permission = uow.permissions.get(permission_id)
    if permission is None:
        raise NotFoundError("Permission not found")
    return permission


@router.post(
    "/",
    dependencies=_CREATE,
    status_code=201,
    response_model=PermissionPublic,
)
def create_permission(
    uow: UowDep, permission_in: PermissionCreate, cache: PermissionCacheDep
) -> Any:
    """
    Create new permission.
    """
    return permission_service.create_permission(uow, permission_in, cache=cache)


@router.patch("/{permission_id}", dependencies=_UPDATE, response_model=PermissionPublic)
def update_permission(
    permission_id: uuid.UUID,
    uow: UowDep,
    permission_in: PermissionUpdate,
    cache: PermissionCacheDep,
) -> Any:
    """
    Update a permission.
    """
    return permission_service.update_permission(
        uow, permission_id, permission_in, cache=cache
    )


@router.delete("/{permission_id}", dependencies=_DELETE, response_model=Message)
def delete_permission(
    permission_id: uuid.UUID, uow: UowDep, cache: PermissionCacheDep
) -> Any:
    """
    Delete a permission.
    """
    permission_service.delete_permission(uow, permission_id, cache=cache)
    return Message(message="Permission deleted successfully")
