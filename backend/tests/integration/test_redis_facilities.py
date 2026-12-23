"""T-6-05 Redis 可选设施骨架（AC-AUTH-03 / AC-AUTH-04 / AC-AUTH-05）。

`TEST_REDIS_URL` 存在才跑，否则 skipif（本机全 skip 为预期）。
键约定（§5.1/§5.3/§5.4）：
- `auth:denylist:jti:{jti}`（logout 黑名单，TTL = exp - now）
- `rbac:u:{user_id}:access`（权限缓存，TTL ≤ RBAC_CACHE_TTL_SECONDS）
- `rbac:epoch`（全局失效计数器，INCR）
- `ratelimit:login:{ip}:{username}`（登录限流，窗口 60s / 10 次失败）
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Generator

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import get_password_hash
from app.domain.entities import UserEntity
from app.persistence.runtime import PersistenceRuntime
from tests.conftest import (
    API_V1,
    api_assign_roles,
    api_create_role,
    api_create_user,
    api_permission_id,
)

REDIS_URL = os.environ.get("TEST_REDIS_URL", "")
RATE_LIMIT_DETAIL = "Too many login attempts, please try again later"

pytestmark = pytest.mark.skipif(not REDIS_URL, reason="TEST_REDIS_URL 未设置")


def _create_user(runtime: PersistenceRuntime, password: str) -> tuple[str, str]:
    """uow 直建随机用户（不经 API），返回 (email, password)。"""
    email = f"redis-{uuid.uuid4().hex}@example.com"
    with runtime.create_uow() as uow:
        uow.users.add(
            UserEntity(
                id=uuid.uuid4(),
                email=email,
                hashed_password=get_password_hash(password),
            )
        )
        uow.commit()
    return email, password


def _token_of(headers: dict[str, str]) -> str:
    return headers["Authorization"].removeprefix("Bearer ")


def _jti(token: str, secret: str) -> str:
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    return str(payload["jti"])


@pytest.fixture()
def redis_settings(test_settings: Settings) -> Settings:
    """复用会话级测试库，叠加 REDIS_URL。"""
    return test_settings.model_copy(update={"REDIS_URL": REDIS_URL})


@pytest.fixture()
def redis_client(redis_settings: Settings) -> Generator[TestClient]:
    """patch app.main.settings → TestClient（lifespan 构建带 Redis 的 runtime）。"""
    import app.main as app_main

    original_settings = app_main.settings  # type: ignore[attr-defined]
    app_main.settings = redis_settings  # type: ignore[attr-defined]
    with TestClient(app_main.app) as c:
        yield c
    app_main.settings = original_settings  # type: ignore[attr-defined]


def test_ac_auth_03_logout_denylist(
    redis_client: TestClient, redis_settings: Settings, runtime: PersistenceRuntime
) -> None:
    """AC-AUTH-03①②③：logout 写 jti 黑名单（TTL>0）、旧 token 403、同用户另一 token 有效。"""
    kv = redis_client.app.state.runtime.kv_client  # type: ignore[attr-defined]
    email, password = _create_user(runtime, uuid.uuid4().hex)
    headers = redis_client.post(
        f"{API_V1}/login/access-token",
        data={"username": email, "password": password},
    )
    assert headers.status_code == 200
    token1 = headers.json()["access_token"]
    jti = _jti(token1, redis_settings.SECRET_KEY)

    logout = redis_client.post(
        f"{API_V1}/login/logout", headers={"Authorization": f"Bearer {token1}"}
    )
    assert logout.status_code == 200
    assert logout.json() == {"message": "Logged out successfully"}
    deny_key = f"auth:denylist:jti:{jti}"
    assert kv.exists(deny_key)
    assert kv.ttl(deny_key) > 0

    stale = redis_client.get(
        f"{API_V1}/users/me", headers={"Authorization": f"Bearer {token1}"}
    )
    assert stale.status_code == 403
    assert stale.json()["detail"] == "Could not validate credentials"

    fresh = redis_client.post(
        f"{API_V1}/login/access-token",
        data={"username": email, "password": password},
    )
    assert fresh.status_code == 200
    ok = redis_client.get(
        f"{API_V1}/users/me",
        headers={"Authorization": f"Bearer {fresh.json()['access_token']}"},
    )
    assert ok.status_code == 200


def test_ac_auth_03_permission_cache(
    redis_client: TestClient,
    superuser_token_headers: dict[str, str],
    test_settings: Settings,
) -> None:
    """AC-AUTH-03④：/rbac/me 后权限缓存键存在且 TTL ≤ RBAC_CACHE_TTL_SECONDS。"""
    kv = redis_client.app.state.runtime.kv_client  # type: ignore[attr-defined]
    me = redis_client.get(f"{API_V1}/rbac/me", headers=superuser_token_headers)
    assert me.status_code == 200
    user_id = str(me.json()["user"]["id"])
    cache_key = f"rbac:u:{user_id}:access"
    assert kv.exists(cache_key)
    ttl = kv.ttl(cache_key)
    assert 0 < ttl <= test_settings.RBAC_CACHE_TTL_SECONDS


def test_ac_auth_03_epoch_bump(
    redis_client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    """AC-AUTH-03⑤：角色授权变更 → rbac:epoch 递增 → 用户 /rbac/me 立即正确。"""
    kv = redis_client.app.state.runtime.kv_client  # type: ignore[attr-defined]
    epoch0 = int(kv.get("rbac:epoch") or 0)

    item_read_id = str(
        api_permission_id(redis_client, superuser_token_headers, "item:read")
    )
    role_id = api_create_role(
        redis_client,
        superuser_token_headers,
        f"redis-role-{uuid.uuid4().hex[:8]}",
        "Redis 角色",
        permission_ids=[item_read_id],
    )
    email = f"epoch-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    user_id = api_create_user(redis_client, superuser_token_headers, email, password)
    api_assign_roles(redis_client, superuser_token_headers, user_id, [])
    redis_client.put(
        f"{API_V1}/users/{user_id}/roles",
        headers=superuser_token_headers,
        json={"role_ids": [str(role_id)]},
    )

    user_headers = redis_client.post(
        f"{API_V1}/login/access-token",
        data={"username": email, "password": password},
    )
    assert user_headers.status_code == 200
    user_token = {"Authorization": f"Bearer {user_headers.json()['access_token']}"}

    me1 = redis_client.get(f"{API_V1}/rbac/me", headers=user_token)
    assert "item:read" in me1.json()["permissions"]

    revoke = redis_client.put(
        f"{API_V1}/roles/{role_id}/permissions",
        headers=superuser_token_headers,
        json={"permission_ids": []},
    )
    assert revoke.status_code == 200
    assert int(kv.get("rbac:epoch") or 0) > epoch0

    me2 = redis_client.get(f"{API_V1}/rbac/me", headers=user_token)
    assert "item:read" not in me2.json()["permissions"]


def test_ac_auth_04_login_rate_limit(
    redis_client: TestClient, runtime: PersistenceRuntime
) -> None:
    """AC-AUTH-04：同 IP+邮箱 60s 内第 11 次失败登录 → 429；成功登录清零计数。"""
    email = f"ratelimit-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    for _ in range(10):
        response = redis_client.post(
            f"{API_V1}/login/access-token",
            data={"username": email, "password": "wrong"},
        )
        assert response.status_code == 400

    limited = redis_client.post(
        f"{API_V1}/login/access-token",
        data={"username": email, "password": "wrong"},
    )
    assert limited.status_code == 429
    assert limited.json()["detail"] == RATE_LIMIT_DETAIL

    _create_user(runtime, password)
    success = redis_client.post(
        f"{API_V1}/login/access-token",
        data={"username": email, "password": password},
    )
    assert success.status_code == 200

    reset = redis_client.post(
        f"{API_V1}/login/access-token",
        data={"username": email, "password": "wrong"},
    )
    assert reset.status_code == 400


def test_ac_auth_05_redis_down_degrades(test_settings: Settings) -> None:
    """AC-AUTH-05：Redis 黑洞地址（连接拒绝）→ 降级直查 DB，业务通过且延迟不劣化。"""
    import app.main as app_main

    broken = test_settings.model_copy(update={"REDIS_URL": "redis://127.0.0.1:1/0"})
    original_settings = app_main.settings  # type: ignore[attr-defined]
    app_main.settings = broken  # type: ignore[attr-defined]
    try:
        with TestClient(app_main.app) as c:
            start = time.perf_counter()
            login = c.post(
                f"{API_V1}/login/access-token",
                data={
                    "username": str(test_settings.FIRST_SUPERUSER),
                    "password": test_settings.FIRST_SUPERUSER_PASSWORD,
                },
            )
            first_elapsed = time.perf_counter() - start
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            start = time.perf_counter()
            me = c.get(f"{API_V1}/users/me", headers=headers)
            second_elapsed = time.perf_counter() - start
            assert me.status_code == 200
            assert second_elapsed <= 2.5
            assert first_elapsed <= 10.0
    finally:
        app_main.settings = original_settings  # type: ignore[attr-defined]
