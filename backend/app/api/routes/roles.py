"""角色路由：CRUD、权限/数据范围分配（规划文档 §6.1；全部 superuser）。"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, PermissionCacheDep, UowDep, require_permission
from app.schemas.common import Message
from app.schemas.role import (
    RoleCreate,
    RoleDataScopeUpdate,
    RoleDetail,
    RolePermissionsPublic,
    RolePermissionsUpdate,
    RolePublic,
    RolesPublic,
    RoleUpdate,
)
from app.services import role_service
from app.services.role_service import RoleDetailData

router = APIRouter(prefix="/roles", tags=["roles"])

_READ = [Depends(require_permission("role:read"))]
_CREATE = [Depends(require_permission("role:create"))]
_UPDATE = [Depends(require_permission("role:update"))]
_DELETE = [Depends(require_permission("role:delete"))]
_ASSIGN = [Depends(require_permission("role:assign-permission"))]


def _to_role_detail(detail: RoleDetailData) -> RoleDetail:
    """`RoleDetailData` → `RoleDetail` 响应模型。"""
    return RoleDetail(
        **RolePublic.model_validate(detail.role).model_dump(),
        permission_ids=detail.permission_ids,
        department_ids=detail.department_ids,
        effective_permission_ids=detail.effective_permission_ids,
    )


@router.get("/", dependencies=_READ, response_model=RolesPublic)
def read_roles(
    uow: UowDep, skip: int = 0, limit: int = 100, q: str | None = None
) -> Any:
    """
    Retrieve roles.
    """
    roles, count = role_service.list_roles(uow, skip=skip, limit=limit, q=q)
    return RolesPublic(
        data=[RolePublic.model_validate(role) for role in roles], count=count
    )


@router.get("/{role_id}", dependencies=_READ, response_model=RoleDetail)
def read_role(role_id: uuid.UUID, uow: UowDep) -> Any:
    """
    Get a specific role by id.
    """
    return _to_role_detail(role_service.get_role_detail(uow, role_id))


@router.post(
    "/",
    dependencies=_CREATE,
    status_code=201,
    response_model=RoleDetail,
)
def create_role(uow: UowDep, role_in: RoleCreate, cache: PermissionCacheDep) -> Any:
    """
    Create new role.
    """
    role = role_service.create_role(uow, role_in, cache=cache)
    return _to_role_detail(role_service.get_role_detail(uow, role.id))


@router.patch("/{role_id}", dependencies=_UPDATE, response_model=RoleDetail)
def update_role(
    role_id: uuid.UUID,
    uow: UowDep,
    role_in: RoleUpdate,
    cache: PermissionCacheDep,
    current_user: CurrentUser,
) -> Any:
    """
    Update a role.
    """
    role_service.update_role(uow, role_id, role_in, cache=cache, actor=current_user)
    return _to_role_detail(role_service.get_role_detail(uow, role_id))


@router.delete("/{role_id}", dependencies=_DELETE, response_model=Message)
def delete_role(role_id: uuid.UUID, uow: UowDep, cache: PermissionCacheDep) -> Any:
    """
    Delete a role.
    """
    role_service.delete_role(uow, role_id, cache=cache)
    return Message(message="Role deleted successfully")


@router.get(
    "/{role_id}/permissions",
    dependencies=_READ,
    response_model=RolePermissionsPublic,
)
def read_role_permissions(role_id: uuid.UUID, uow: UowDep) -> Any:
    """
    Get a role's permissions.
    """
    detail = role_service.get_role_detail(uow, role_id)
    return RolePermissionsPublic(
        role_id=role_id,
        permission_ids=detail.permission_ids,
        effective_permission_ids=detail.effective_permission_ids,
    )


@router.put(
    "/{role_id}/permissions",
    dependencies=_ASSIGN,
    response_model=RolePermissionsPublic,
)
def update_role_permissions(
    role_id: uuid.UUID,
    uow: UowDep,
    body: RolePermissionsUpdate,
    cache: PermissionCacheDep,
) -> Any:
    """
    Replace a role's permissions.
    """
    role_service.set_role_permissions(uow, role_id, body.permission_ids, cache=cache)
    detail = role_service.get_role_detail(uow, role_id)
    return RolePermissionsPublic(
        role_id=role_id,
        permission_ids=detail.permission_ids,
        effective_permission_ids=detail.effective_permission_ids,
    )


@router.put("/{role_id}/data-scope", dependencies=_UPDATE, response_model=RoleDetail)
def update_role_data_scope(
    role_id: uuid.UUID,
    uow: UowDep,
    body: RoleDataScopeUpdate,
    cache: PermissionCacheDep,
) -> Any:
    """
    Replace a role's data scope.
    """
    role_service.set_role_data_scope(
        uow, role_id, body.data_scope, body.department_ids, cache=cache
    )
    return _to_role_detail(role_service.get_role_detail(uow, role_id))
