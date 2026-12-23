"""认证服务：登录认证、令牌签发/登出、密码恢复（规划文档 §5.1/§5.4/§5.5）。

- ``authenticate``：DUMMY_HASH 防时序攻击；pwdlib 自动升级哈希（Argon2→Bcrypt 迁移）。
- ``create_token_for_user``：签发含 ``ver``（当前 token_version）的访问令牌。
- ``logout``：以令牌剩余有效期为 TTL 将 ``jti`` 写入 denylist。
- ``reset_password``：成功后 ``token_version += 1`` 使旧令牌全部失效。
- 登录限流接口为薄包装，键格式 ``ratelimit:login:{ip}:{username}``（§5.4）。
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from logging import getLogger

from app.cache.denylist import TokenDenylist
from app.cache.rate_limit import LoginRateLimiter
from app.core.config import settings
from app.core.exceptions import RuleViolationError
from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.domain.entities import UserEntity
from app.repositories.ports import UnitOfWork
from app.schemas.auth import TokenPayload
from app.utils import verify_password_reset_token

logger = getLogger(__name__)

# 固定假哈希：用户不存在时同样执行一次密码校验，抹平响应时间差（§5.5）
DUMMY_HASH = get_password_hash("DummyHash123!")


def authenticate(uow: UnitOfWork, email: str, password: str) -> UserEntity | None:
    """按邮箱认证；成功返回实体（哈希需升级时自动重写），失败返回 None。"""
    user = uow.users.get_by_email(email)
    if user is None:
        verify_password(password, DUMMY_HASH)
        return None
    is_correct, updated_hash = verify_password(password, user.hashed_password)
    if not is_correct:
        return None
    if updated_hash is not None:
        user = replace(user, hashed_password=updated_hash)
        uow.users.save(user)
        # 哈希升级必须落库（模板原语义：authenticate 内 commit 持久化升级结果）
        uow.commit()
    return user


def create_token_for_user(
    user: UserEntity, expires_delta: timedelta | None = None
) -> str:
    """签发用户访问令牌；``ver`` 取当前 ``token_version``（§5.1）。"""
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return create_access_token(
        subject=user.id, expires_delta=expires_delta, token_version=user.token_version
    )


def logout(denylist: TokenDenylist, token_payload: TokenPayload) -> None:
    """将令牌 ``jti`` 加入 denylist，TTL 为剩余有效期；过期/无 jti 时 no-op。"""
    if token_payload.jti is None or token_payload.exp is None:
        return
    ttl_seconds = int(token_payload.exp - datetime.now(UTC).timestamp())
    if ttl_seconds > 0:
        denylist.add(token_payload.jti, ttl_seconds)


def reset_password(uow: UnitOfWork, token: str, new_password: str) -> UserEntity:
    """密码恢复：校验重置令牌后设置新密码并递增 ``token_version``。"""
    email = verify_password_reset_token(token)
    if email is None:
        raise RuleViolationError("Invalid token")
    user = uow.users.get_by_email(email)
    if user is None:
        raise RuleViolationError("Invalid token")
    if not user.is_active:
        raise RuleViolationError("Inactive user")
    updated = replace(
        user,
        hashed_password=get_password_hash(new_password),
        token_version=user.token_version + 1,
    )
    uow.users.save(updated)
    uow.commit()
    return updated


def login_rate_limit_key(ip: str, username: str) -> str:
    """登录限流键：``ratelimit:login:{ip}:{username}``（§5.4）。"""
    return f"ratelimit:login:{ip}:{username}"


def check_login_rate_limit(limiter: LoginRateLimiter, ip: str, username: str) -> bool:
    """是否已达限流上限（KV 不可用时放行）。"""
    return limiter.is_limited(ip, username)


def record_login_failure(limiter: LoginRateLimiter, ip: str, username: str) -> int:
    """记录一次失败登录，返回当前计数。"""
    return limiter.record_failure(ip, username)


def reset_login_rate_limit(limiter: LoginRateLimiter, ip: str, username: str) -> None:
    """登录成功后清零计数。"""
    limiter.reset(ip, username)
