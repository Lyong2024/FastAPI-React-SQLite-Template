"""用户路由：CRUD、自助资料/密码、注册、角色分配（规划文档 §5.2/§6.2）。"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import (
    CurrentUser,
    PermissionCacheDep,
    UowDep,
    require_permission,
)
from app.core.config import settings
from app.schemas.common import Message
from app.schemas.user import (
    UpdatePassword,
    UserCreate,
    UserPublic,
    UserRegister,
    UserRoleBrief,
    UserRolesPublic,
    UserRolesUpdate,
    UsersPublic,
    UserUpdate,
    UserUpdateMe,
)
from app.services import user_service
from app.utils import generate_new_account_email, send_email

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/",
    dependencies=[Depends(require_permission("user:read"))],
    response_model=UsersPublic,
)
def read_users(
    uow: UowDep,
    skip: int = 0,
    limit: int = 100,
    q: str | None = None,
    department_id: uuid.UUID | None = None,
) -> Any:
    """
    Retrieve users.
    """
    users, count = user_service.list_users(
        uow, skip=skip, limit=limit, q=q, department_id=department_id
    )
    users_public = [UserPublic.model_validate(user) for user in users]
    return UsersPublic(data=users_public, count=count)


@router.post(
    "/",
    dependencies=[Depends(require_permission("user:create"))],
    response_model=UserPublic,
)
def create_user(uow: UowDep, user_in: UserCreate) -> Any:
    """
    Create new user.
    """
    user = user_service.create_user(uow, user_in)
    if settings.emails_enabled and user_in.email:
        email_data = generate_new_account_email(
            email_to=user_in.email, username=user_in.email, password=user_in.password
        )
        send_email(
            email_to=user_in.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
        )
    return user


@router.patch("/me", response_model=UserPublic)
def update_user_me(
    *, uow: UowDep, user_in: UserUpdateMe, current_user: CurrentUser
) -> Any:
    """
    Update own user.
    """
    return user_service.update_me(uow, current_user, user_in)


@router.patch("/me/password", response_model=Message)
def update_password_me(
    *, uow: UowDep, body: UpdatePassword, current_user: CurrentUser
) -> Any:
    """
    Update own password.
    """
    user_service.update_password(uow, current_user, body)
    return Message(message="Password updated successfully")


@router.get("/me", response_model=UserPublic)
def read_user_me(current_user: CurrentUser) -> Any:
    """
    Get current user.
    """
    return current_user


@router.delete("/me", response_model=Message)
def delete_user_me(uow: UowDep, current_user: CurrentUser) -> Any:
    """
    Delete own user.
    """
    if current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="Super users are not allowed to delete themselves"
        )
    user_service.delete_user(uow, current_user, current_user.id)
    return Message(message="User deleted successfully")


@router.post("/signup", response_model=UserPublic)
def register_user(uow: UowDep, user_in: UserRegister) -> Any:
    """
    Create new user without the need to be logged in.
    """
    user = user_service.create_user(
        uow, UserCreate(**user_in.model_dump()), is_self_signup=True
    )
    return user


@router.get("/{user_id}", response_model=UserPublic)
def read_user_by_id(user_id: uuid.UUID, uow: UowDep, current_user: CurrentUser) -> Any:
    """
    Get a specific user by id.
    """
    user = uow.users.get(user_id)
    if user is not None and user.id == current_user.id:
        return user
    # 非本人：需持有 user:read（superuser 旁路由 require_permission 内部处理）
    require_permission("user:read")(current_user, uow)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.patch(
    "/{user_id}",
    dependencies=[Depends(require_permission("user:update"))],
    response_model=UserPublic,
)
def update_user(
    *,
    uow: UowDep,
    current_user: CurrentUser,
    user_id: uuid.UUID,
    user_in: UserUpdate,
    cache: PermissionCacheDep,
) -> Any:
    """
    Update a user.
    """
    db_user = user_service.update_user(uow, current_user, user_id, user_in, cache=cache)
    return db_user


@router.delete("/{user_id}", dependencies=[Depends(require_permission("user:delete"))])
def delete_user(
    uow: UowDep,
    current_user: CurrentUser,
    user_id: uuid.UUID,
    cache: PermissionCacheDep,
) -> Message:
    """
    Delete a user.
    """
    user_service.delete_user(uow, current_user, user_id, cache=cache)
    return Message(message="User deleted successfully")


@router.get(
    "/{user_id}/roles",
    dependencies=[Depends(require_permission("user:read"))],
    response_model=UserRolesPublic,
)
def read_user_roles(user_id: uuid.UUID, uow: UowDep) -> Any:
    """
    Get a specific user's roles.
    """
    roles = user_service.get_user_roles(uow, user_id)
    return UserRolesPublic(
        user_id=user_id,
        roles=[
            UserRoleBrief(id=role.id, code=role.code, name=role.name) for role in roles
        ],
    )


@router.put(
    "/{user_id}/roles",
    dependencies=[Depends(require_permission("user:assign-role"))],
    response_model=UserRolesPublic,
)
def update_user_roles(
    user_id: uuid.UUID,
    body: UserRolesUpdate,
    uow: UowDep,
    current_user: CurrentUser,
    cache: PermissionCacheDep,
) -> Any:
    """
    Replace a user's roles.
    """
    roles = user_service.set_user_roles(
        uow, user_id, body.role_ids, actor=current_user, cache=cache
    )
    return UserRolesPublic(
        user_id=user_id,
        roles=[
            UserRoleBrief(id=role.id, code=role.code, name=role.name) for role in roles
        ],
    )
