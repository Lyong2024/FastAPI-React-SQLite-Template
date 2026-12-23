"""AC-AUTH-02：令牌失效（无 Redis 分支，§12 / §5.1）。

使用一次性随机用户（不动模块 superuser）：
- PATCH /users/me/password 后旧 token 403；
- 重置密码（generate_password_reset_token + POST /reset-password/）后旧 token 失效；
- superuser 置 is_active=false 后该用户 400 "Inactive user"；
- POST /login/logout 返回成功文案。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.utils import generate_password_reset_token

API = "/api/v1"
COULD_NOT_VALIDATE = "Could not validate credentials"


def _mk_user(client: TestClient, headers: dict[str, str]) -> tuple[str, str, str]:
    """随机用户，返回 (email, password, user_id)。"""
    password = uuid.uuid4().hex
    email = f"revoke-{uuid.uuid4().hex}@example.com"
    created = client.post(
        f"{API}/users/", headers=headers, json={"email": email, "password": password}
    )
    assert created.status_code == 200
    return email, password, created.json()["id"]


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_ac_auth_02_password_change_revokes_old_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-AUTH-02①：修改密码后旧 token 403。"""
    email, password, _ = _mk_user(client, superuser_token_headers)
    headers = _login(client, email, password)

    changed = client.patch(
        f"{API}/users/me/password",
        headers=headers,
        json={"current_password": password, "new_password": uuid.uuid4().hex},
    )
    assert changed.status_code == 200

    stale = client.get(f"{API}/users/me", headers=headers)
    assert stale.status_code == 403
    assert stale.json()["detail"] == COULD_NOT_VALIDATE


def test_ac_auth_02_reset_password_revokes_old_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-AUTH-02②：重置密码后旧 token 失效。"""
    email, password, _ = _mk_user(client, superuser_token_headers)
    headers = _login(client, email, password)

    token = generate_password_reset_token(email)
    new_password = uuid.uuid4().hex
    reset = client.post(
        f"{API}/reset-password/", json={"new_password": new_password, "token": token}
    )
    assert reset.status_code == 200

    stale = client.get(f"{API}/users/me", headers=headers)
    assert stale.status_code == 403
    assert stale.json()["detail"] == COULD_NOT_VALIDATE

    fresh = _login(client, email, new_password)
    ok = client.get(f"{API}/users/me", headers=fresh)
    assert ok.status_code == 200


def test_ac_auth_02_deactivate_user(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-AUTH-02③：superuser 置 is_active=false → 该用户立即 400 "Inactive user"。"""
    email, password, user_id = _mk_user(client, superuser_token_headers)
    headers = _login(client, email, password)

    deactivated = client.patch(
        f"{API}/users/{user_id}",
        headers=superuser_token_headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200

    response = client.get(f"{API}/users/me", headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Inactive user"


def test_ac_auth_02_logout_success(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-AUTH-02④：/login/logout 返回成功文案且不报错（无 Redis 不写黑名单）。"""
    logout = client.post(f"{API}/login/logout", headers=superuser_token_headers)
    assert logout.status_code == 200
    assert logout.json() == {"message": "Logged out successfully"}
