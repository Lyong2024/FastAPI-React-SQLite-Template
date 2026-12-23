"""AC-RBAC-09：默认角色绑定（§12）。

三条创建路径（/users/signup、POST /users/、/private/users/）均自动绑定 user 角色
（GET /users/{id}/roles 可见），且登录后 Items 访问可用。
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"


def _check_user_role_and_items(
    client: TestClient, headers: dict[str, str], user_id: str, email: str, password: str
) -> None:
    """断言默认角色绑定 + 登录 + Items 读写。"""
    roles = client.get(f"{API}/users/{user_id}/roles", headers=headers)
    assert roles.status_code == 200
    assert any(r["code"] == "user" for r in roles.json()["roles"])

    login = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert login.status_code == 200
    user_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = client.post(
        f"{API}/items/", headers=user_headers, json={"title": "t", "description": "d"}
    )
    assert created.status_code == 200


@pytest.mark.parametrize("path", ["signup", "admin", "private"])
def test_ac_rbac_09_default_role(
    client: TestClient, superuser_token_headers: dict[str, str], path: str
) -> None:
    """AC-RBAC-09：三条创建路径均自动绑定 user 角色。"""
    email = f"default-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    if path == "signup":
        response = client.post(
            f"{API}/users/signup", json={"email": email, "password": password}
        )
    elif path == "admin":
        response = client.post(
            f"{API}/users/",
            headers=superuser_token_headers,
            json={"email": email, "password": password},
        )
    else:
        response = client.post(
            f"{API}/private/users/",
            headers=superuser_token_headers,
            json={"email": email, "password": password},
        )
    assert response.status_code == 200
    _check_user_role_and_items(
        client, superuser_token_headers, response.json()["id"], email, password
    )
