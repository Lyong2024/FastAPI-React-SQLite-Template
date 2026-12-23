"""auth_service 单测：认证、令牌、登出、密码恢复、限流接口。"""

import jwt
import pytest

from app.cache.denylist import TokenDenylist
from app.cache.rate_limit import LoginRateLimiter
from app.core.config import settings
from app.core.exceptions import RuleViolationError
from app.core.security import get_password_hash
from app.domain.entities import UserEntity
from app.schemas.auth import TokenPayload
from app.services import auth_service
from app.utils import generate_password_reset_token
from tests.services.conftest import FakeUnitOfWork, make_user


def test_authenticate_success(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "login@example.com")
    uow.users.save(
        UserEntity(
            id=user.id,
            email=user.email,
            hashed_password=get_password_hash("Secret123!"),
        )
    )
    result = auth_service.authenticate(uow, "login@example.com", "Secret123!")
    assert result is not None
    assert result.id == user.id


def test_authenticate_wrong_password(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "login@example.com")
    uow.users.save(
        UserEntity(
            id=user.id,
            email=user.email,
            hashed_password=get_password_hash("Secret123!"),
        )
    )
    assert auth_service.authenticate(uow, "login@example.com", "wrong") is None


def test_authenticate_missing_user_does_not_leak(uow: FakeUnitOfWork) -> None:
    assert auth_service.authenticate(uow, "nobody@example.com", "x") is None


def test_authenticate_upgrades_hash(uow: FakeUnitOfWork) -> None:
    user_id = make_user(uow, "legacy@example.com").id
    # Bcrypt 旧哈希：pwdlib verify_and_update 应返回新哈希并触发保存
    from pwdlib.hashers.bcrypt import BcryptHasher

    legacy = BcryptHasher().hash("Secret123!")
    uow.users.save(
        UserEntity(id=user_id, email="legacy@example.com", hashed_password=legacy)
    )
    result = auth_service.authenticate(uow, "legacy@example.com", "Secret123!")
    assert result is not None
    saved = uow.users.get(user_id)
    assert saved is not None
    assert saved.hashed_password != legacy


def test_create_token_for_user_carries_claims(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "tok@example.com", token_version=3)
    token = auth_service.create_token_for_user(user)
    decoded = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    assert decoded["sub"] == str(user.id)
    assert decoded["ver"] == 3
    assert isinstance(decoded["jti"], str) and len(decoded["jti"]) == 32
    assert "exp" in decoded and "iat" in decoded


def test_create_token_jti_unique(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "jti@example.com")
    jti_1 = jwt.decode(
        auth_service.create_token_for_user(user),
        settings.SECRET_KEY,
        algorithms=["HS256"],
    )["jti"]
    jti_2 = jwt.decode(
        auth_service.create_token_for_user(user),
        settings.SECRET_KEY,
        algorithms=["HS256"],
    )["jti"]
    assert jti_1 != jti_2


def test_logout_adds_jti(denylist: TokenDenylist, uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "out@example.com")
    token = auth_service.create_token_for_user(user)
    payload = TokenPayload(
        **jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    )
    assert payload.jti is not None
    auth_service.logout(denylist, payload)
    assert denylist.is_revoked(payload.jti)


def test_logout_expired_token_noop(denylist: TokenDenylist) -> None:
    payload = TokenPayload(jti="old", exp=1)  # 已过期
    auth_service.logout(denylist, payload)
    assert not denylist.is_revoked("old")


def test_logout_missing_claims_noop(denylist: TokenDenylist) -> None:
    auth_service.logout(denylist, TokenPayload())
    auth_service.logout(denylist, TokenPayload(jti="x"))  # 无 exp


def test_reset_password_increments_token_version(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "reset@example.com", token_version=1)
    uow.users.save(
        UserEntity(
            id=user.id,
            email=user.email,
            hashed_password=get_password_hash("OldPass1!"),
            token_version=1,
        )
    )
    token = generate_password_reset_token(email="reset@example.com")
    updated = auth_service.reset_password(uow, token, "NewPass1!")
    assert updated.token_version == 2
    assert uow.commits == 1


def test_reset_password_invalid_token(uow: FakeUnitOfWork) -> None:
    with pytest.raises(RuleViolationError) as exc_info:
        auth_service.reset_password(uow, "not-a-token", "NewPass1!")
    assert str(exc_info.value) == "Invalid token"


def test_reset_password_inactive_user(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "inactive@example.com")
    uow.users.save(
        UserEntity(
            id=user.id,
            email=user.email,
            hashed_password=get_password_hash("x"),
            is_active=False,
        )
    )
    token = generate_password_reset_token(email="inactive@example.com")
    with pytest.raises(RuleViolationError) as exc_info:
        auth_service.reset_password(uow, token, "NewPass1!")
    assert str(exc_info.value) == "Inactive user"


def test_login_rate_limit_wrappers(rate_limiter: LoginRateLimiter) -> None:
    assert not auth_service.check_login_rate_limit(rate_limiter, "1.2.3.4", "u@x.com")
    auth_service.record_login_failure(rate_limiter, "1.2.3.4", "u@x.com")
    auth_service.record_login_failure(rate_limiter, "1.2.3.4", "u@x.com")
    auth_service.record_login_failure(rate_limiter, "1.2.3.4", "u@x.com")
    assert auth_service.check_login_rate_limit(rate_limiter, "1.2.3.4", "u@x.com")
    auth_service.reset_login_rate_limit(rate_limiter, "1.2.3.4", "u@x.com")
    assert not auth_service.check_login_rate_limit(rate_limiter, "1.2.3.4", "u@x.com")


def test_login_rate_limit_key_format() -> None:
    assert (
        auth_service.login_rate_limit_key("9.9.9.9", "u@x.com")
        == "ratelimit:login:9.9.9.9:u@x.com"
    )
