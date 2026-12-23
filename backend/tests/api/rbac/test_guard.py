"""AC-RBAC-03：权限守卫（require_permissions）（§12）。

- 普通用户（无 role:read）GET /roles/ → 403 "The user doesn't have enough privileges"；
- 授予含 role:read 的自定义角色后，同一端点 200；
- superuser 恒 200。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from tests.conftest import api_create_role, api_permission_id

API = "/api/v1"


def test_ac_rbac_03_normal_user_forbidden(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-03①：无权限用户访问受保护端点 → 403 统一文案。"""
    response = client.get(f"{API}/roles/", headers=normal_user_token_headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "The user doesn't have enough privileges"


def test_ac_rbac_03_grant_enables_access(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-03②：授予 role:read 后同端点 200。"""
    permission_id = api_permission_id(client, superuser_token_headers, "role:read")
    role_id = api_create_role(
        client,
        superuser_token_headers,
        f"guard-{uuid.uuid4().hex[:8]}",
        "守卫角色",
        permission_ids=[str(permission_id)],
    )

    email = f"guard-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert created.status_code == 200
    user_id = created.json()["id"]
    assigned = client.put(
        f"{API}/users/{user_id}/roles",
        headers=superuser_token_headers,
        json={"role_ids": [str(role_id)]},
    )
    assert assigned.status_code == 200

    login = client.post(
        f"{API}/login/access-token",
        data={"username": email, "password": password},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.get(f"{API}/roles/", headers=headers)
    assert response.status_code == 200


def test_ac_rbac_03_superuser_always_allowed(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-03③：superuser 访问受保护端点恒 200。"""
    response = client.get(f"{API}/roles/", headers=superuser_token_headers)
    assert response.status_code == 200
