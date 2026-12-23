"""AC-AUTH-01：JWT 签发 claims（§12 / §5.1）。

登录返回 token 解码后包含 sub/exp/iat/jti/ver；iat 为合理 UTC 时间戳；
同用户两次登录 jti 不同。
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import jwt
from fastapi.testclient import TestClient

from app.core.config import Settings

API = "/api/v1"


def _decode(token: str, secret: str) -> dict[str, Any]:
    return jwt.decode(token, secret, algorithms=["HS256"])


def test_ac_auth_01_claims_complete(
    client: TestClient,  # noqa: ARG001 — 夹具依赖，触发会话库初始化
    superuser_token_headers: dict[str, str],
    test_settings: Settings,
) -> None:
    """AC-AUTH-01①：sub/exp/iat/jti/ver 齐全，sub 为用户 id，ver=0。"""
    token = superuser_token_headers["Authorization"].removeprefix("Bearer ")
    payload = _decode(token, test_settings.SECRET_KEY)
    me = client.get(f"{API}/users/me", headers=superuser_token_headers).json()
    assert payload["sub"] == me["id"]
    assert "exp" in payload
    assert "iat" in payload
    assert payload["jti"]
    assert payload["ver"] == 0


def test_ac_auth_01_iat_utc_sane(
    client: TestClient,  # noqa: ARG001 — 夹具依赖，触发会话库初始化
    superuser_token_headers: dict[str, str],
    test_settings: Settings,
) -> None:
    """AC-AUTH-01②：iat 为合理的 UTC Unix 时间戳。"""
    token = superuser_token_headers["Authorization"].removeprefix("Bearer ")
    payload = _decode(token, test_settings.SECRET_KEY)
    now = time.time()
    assert now - 60 <= payload["iat"] <= now + 60


def test_ac_auth_01_two_logins_different_jti(
    client: TestClient, superuser_token_headers: dict[str, str], test_settings: Settings
) -> None:
    """AC-AUTH-01③：同用户两次登录 jti 不同。"""
    email = f"jwt-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert created.status_code == 200

    first = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert first.status_code == 200
    second = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert second.status_code == 200

    jti1 = _decode(first.json()["access_token"], test_settings.SECRET_KEY)["jti"]
    jti2 = _decode(second.json()["access_token"], test_settings.SECRET_KEY)["jti"]
    assert jti1 != jti2
