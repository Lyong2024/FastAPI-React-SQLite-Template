"""登录路由：令牌签发/登出、令牌测试、密码恢复（规划文档 §5.1/§5.4/§5.5）。"""

from typing import Annotated, Any

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import ValidationError

from app.api.deps import (
    CurrentUser,
    DenylistDep,
    RuntimeDep,
    UowDep,
    require_permission,
    reusable_oauth2,
)
from app.cache.rate_limit import LoginRateLimiter
from app.core.config import settings
from app.core.exceptions import RuleViolationError, TooManyRequestsError
from app.persistence.runtime import PersistenceRuntime
from app.schemas.auth import NewPassword, Token, TokenPayload
from app.schemas.common import Message
from app.schemas.user import UserPublic
from app.services import auth_service
from app.utils import (
    generate_password_reset_token,
    generate_reset_password_email,
    send_email,
)

router = APIRouter(tags=["login"])


def _login_rate_limiter(runtime: PersistenceRuntime) -> LoginRateLimiter:
    """按 settings 构建登录限流器（KV 不可用时自动降级放行）。"""
    return LoginRateLimiter(
        runtime.kv_client,
        enabled=settings.LOGIN_RATE_LIMIT_ENABLED,
        max_attempts=settings.LOGIN_RATE_LIMIT_MAX,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )


@router.post("/login/access-token")
def login_access_token(
    request: Request,
    uow: UowDep,
    runtime: RuntimeDep,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> Token:
    """
    OAuth2 compatible token login, get an access token for future requests
    """
    ip = request.client.host if request.client else "unknown"
    limiter = _login_rate_limiter(runtime)
    if auth_service.check_login_rate_limit(limiter, ip, form_data.username):
        raise TooManyRequestsError("Too many login attempts, please try again later")
    user = auth_service.authenticate(
        uow, email=form_data.username, password=form_data.password
    )
    if not user:
        auth_service.record_login_failure(limiter, ip, form_data.username)
        raise RuleViolationError("Incorrect email or password")
    if not user.is_active:
        auth_service.record_login_failure(limiter, ip, form_data.username)
        raise RuleViolationError("Inactive user")
    auth_service.reset_login_rate_limit(limiter, ip, form_data.username)
    return Token(access_token=auth_service.create_token_for_user(user))


@router.post("/login/logout")
def logout(
    token: Annotated[str, Depends(reusable_oauth2)],
    denylist: DenylistDep,
) -> Message:
    """
    Logout: revoke the current access token until its natural expiry
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        token_payload = TokenPayload(**payload)
    except jwt.InvalidTokenError, ValidationError:
        raise HTTPException(
            status_code=403, detail="Could not validate credentials"
        ) from None
    auth_service.logout(denylist, token_payload)
    return Message(message="Logged out successfully")


@router.post("/login/test-token", response_model=UserPublic)
def test_token(current_user: CurrentUser) -> Any:
    """
    Test access token
    """
    return current_user


@router.post("/password-recovery/{email}")
def recover_password(email: str, uow: UowDep) -> Message:
    """
    Password Recovery
    """
    user = uow.users.get_by_email(email)

    # Always return the same response to prevent email enumeration attacks
    # Only send email if user actually exists
    if user:
        password_reset_token = generate_password_reset_token(email=email)
        email_data = generate_reset_password_email(
            email_to=user.email, email=email, token=password_reset_token
        )
        send_email(
            email_to=user.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
        )
    return Message(
        message="If that email is registered, we sent a password recovery link"
    )


@router.post("/reset-password/")
def reset_password(uow: UowDep, body: NewPassword) -> Message:
    """
    Reset password
    """
    auth_service.reset_password(uow, token=body.token, new_password=body.new_password)
    return Message(message="Password updated successfully")


@router.post(
    "/password-recovery-html-content/{email}",
    dependencies=[Depends(require_permission("user:read"))],
    response_class=HTMLResponse,
)
def recover_password_html_content(email: str, uow: UowDep) -> Any:
    """
    HTML Content for Password Recovery
    """
    user = uow.users.get_by_email(email)

    if not user:
        raise HTTPException(
            status_code=404,
            detail="The user with this username does not exist in the system.",
        )
    password_reset_token = generate_password_reset_token(email=email)
    email_data = generate_reset_password_email(
        email_to=user.email, email=email, token=password_reset_token
    )

    return HTMLResponse(
        content=email_data.html_content, headers={"subject:": email_data.subject}
    )
