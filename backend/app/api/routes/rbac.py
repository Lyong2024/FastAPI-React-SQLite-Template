"""RBAC 聚合路由：`GET /rbac/me` 前端动态菜单与按钮鉴权数据源（规划文档 §9.3）。"""

from typing import Any

from fastapi import APIRouter

from app.api.deps import CurrentUser, PermissionCacheDep, UowDep
from app.schemas.rbac import DataScopePublic, MeAccessPublic
from app.schemas.role import RoleBrief
from app.schemas.user import UserPublic
from app.services import access_service

router = APIRouter(prefix="/rbac", tags=["rbac"])


@router.get("/me", response_model=MeAccessPublic)
def read_me(uow: UowDep, current_user: CurrentUser, cache: PermissionCacheDep) -> Any:
    """
    Get current user's RBAC access snapshot.
    """
    me = access_service.get_me_access(uow, current_user, cache=cache)
    active_roles = [
        role for role in uow.users.get_roles(current_user.id) if role.is_active
    ]
    return MeAccessPublic(
        user=UserPublic.model_validate(current_user),
        roles=[
            RoleBrief(id=role.id, code=role.code, name=role.name)
            for role in active_roles
        ],
        permissions=sorted(me.permissions),
        data_scope=DataScopePublic(
            allow_all=me.data_scope.allow_all,
            department_ids=sorted(me.data_scope.department_ids),
            include_self=me.data_scope.include_self,
        ),
        menus=me.menus,
    )
