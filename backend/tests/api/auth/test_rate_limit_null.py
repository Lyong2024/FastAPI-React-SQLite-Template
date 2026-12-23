"""AC-AUTH-04（无 Redis 分支）：NullRateLimiter 不限流不报错（§12 / §5.4）。

同一邮箱连续 11 次失败登录全部 400，绝不出现 429。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

API = "/api/v1"


def test_ac_auth_04_no_redis_no_limit(client: TestClient) -> None:
    """AC-AUTH-04②：无 Redis 时限流器为空操作，11 次失败登录均 400。"""
    email = f"nullrl-{uuid.uuid4().hex}@example.com"
    for _ in range(11):
        response = client.post(
            f"{API}/login/access-token",
            data={"username": email, "password": "wrong"},
        )
        assert response.status_code == 400
