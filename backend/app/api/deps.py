"""API 依赖注入（规划文档 §3.5/§3.6）：runtime、uow、认证、权限检查。"""

from __future__ import annotations

from collections.abc import Callable, Generator
from typing import Annotated, Any, Literal
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError

from app.cache.denylist import TokenDenylist
from app.cache.permission_cache import PermissionCache
from app.core import security
from app.core.config import settings
from app.domain.entities import UserEntity
from app.persistence.runtime import PersistenceRuntime
from app.repositories.ports import UnitOfWork
from app.schemas.auth import TokenPayload
from app.services import access_service

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token",
    auto_error=False,
)

TokenDep = Annotated[str | None, Depends(reusable_oauth2)]


def get_runtime(request: Request) -> PersistenceRuntime:
    """从 app.state 读取 PersistenceRuntime。"""
    return request.app.state.runtime  # type: ignore[no-any-return]


RuntimeDep = Annotated[PersistenceRuntime, Depends(get_runtime)]


def get_uow(runtime: RuntimeDep) -> Generator[UnitOfWork]:
    """构建 UnitOfWork 并在请求结束后关闭。"""
    uow = runtime.create_uow()
    try:
        yield uow
    finally:
        uow.close()


UowDep = Annotated[UnitOfWork, Depends(get_uow)]


def get_current_user(
    runtime: RuntimeDep,
    uow: UowDep,
    token: TokenDep,
) -> UserEntity:
    """解析 JWT 并加载用户；失败时按规划文档 §5.5 抛出对应异常。"""
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except InvalidTokenError, ValidationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        ) from None
    if token_data.sub is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    try:
        user_id = UUID(token_data.sub)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        ) from None
    user = uow.users.get(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    if token_data.ver != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    if runtime.kv_client is not None:
        denylist = TokenDenylist(runtime.kv_client)
        if token_data.jti and denylist.is_revoked(token_data.jti):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Could not validate credentials",
            )
    return user


CurrentUser = Annotated["UserEntity", Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> UserEntity:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges",
        )
    return current_user


def require_permission(
    *codes: str, mode: Literal["all", "any"] = "all"
) -> Callable[..., Any]:
    """权限检查工厂；superuser 旁路，否则检查 access_service.get_permission_codes。"""

    def dependency(current_user: CurrentUser, uow: UowDep) -> UserEntity:
        if current_user.is_superuser:
            return current_user
        permission_codes = access_service.get_permission_codes(uow, current_user)
        if mode == "all":
            if not set(codes).issubset(permission_codes):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="The user doesn't have enough privileges",
                )
        else:  # mode == "any"
            if not set(codes) & permission_codes:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="The user doesn't have enough privileges",
                )
        return current_user

    return dependency


def get_permission_cache(runtime: RuntimeDep) -> PermissionCache:
    """构建 PermissionCache（KV 不可用时返回 NullCache 占位）。"""
    return PermissionCache(runtime.kv_client)


PermissionCacheDep = Annotated[PermissionCache, Depends(get_permission_cache)]


def get_denylist(runtime: RuntimeDep) -> TokenDenylist:
    """构建 TokenDenylist。"""
    return TokenDenylist(runtime.kv_client)


DenylistDep = Annotated[TokenDenylist, Depends(get_denylist)]
