"""AC-RBAC-08：防提权（§12）。

admin（非 superuser）角色用户：
- 创建/修改/删除 super_admin 角色 → 400/403；
- 给任何用户分配/移除 super_admin → 403；
- PATCH /users/{id} 传 is_superuser=true → 403；
- 修改/删除 is_superuser=true 用户 → 403。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

API = "/api/v1"


def _super_admin_role_id(client: TestClient, headers: dict[str, str]) -> str:
    """查内置 super_admin 角色 id。"""
    response = client.get(f"{API}/roles/", params={"q": "super_admin"}, headers=headers)
    assert response.status_code == 200
    match = next(r for r in response.json()["data"] if r["code"] == "super_admin")
    return str(match["id"])


def test_ac_rbac_08_admin_cannot_touch_super_admin_role(
    client: TestClient,
    admin_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],  # noqa: ARG001 — 夹具依赖（建 admin 用户）
) -> None:
    """AC-RBAC-08①：admin 修改/删除 super_admin → 400/403；PUT permissions → 400。"""
    role_id = _super_admin_role_id(client, admin_token_headers)

    patched = client.patch(
        f"{API}/roles/{role_id}", headers=admin_token_headers, json={"name": "hacked"}
    )
    assert patched.status_code in (400, 403)

    deleted = client.delete(f"{API}/roles/{role_id}", headers=admin_token_headers)
    assert deleted.status_code in (400, 403)

    perms = client.put(
        f"{API}/roles/{role_id}/permissions",
        headers=admin_token_headers,
        json={"permission_ids": []},
    )
    assert perms.status_code == 400


def test_ac_rbac_08_admin_cannot_assign_super_admin(
    client: TestClient,
    admin_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
) -> None:
    """AC-RBAC-08②：admin 给普通用户分配/移除 super_admin → 403。"""
    email = f"esc-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert created.status_code == 200
    user_id = created.json()["id"]
    role_id = _super_admin_role_id(client, admin_token_headers)

    assigned = client.put(
        f"{API}/users/{user_id}/roles",
        headers=admin_token_headers,
        json={"role_ids": [role_id]},
    )
    assert assigned.status_code == 403
    assert assigned.json()["detail"] == "The user doesn't have enough privileges"

    # 先由 superuser 授上 super_admin，再验证 admin 无法移除（对称差含 super_admin → 403）
    granted = client.put(
        f"{API}/users/{user_id}/roles",
        headers=superuser_token_headers,
        json={"role_ids": [role_id]},
    )
    assert granted.status_code == 200

    removed = client.put(
        f"{API}/users/{user_id}/roles",
        headers=admin_token_headers,
        json={"role_ids": []},
    )
    assert removed.status_code == 403


def test_ac_rbac_08_admin_cannot_set_is_superuser(
    client: TestClient,
    admin_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
) -> None:
    """AC-RBAC-08③：admin PATCH /users/{id} 传 is_superuser=true → 403。"""
    email = f"esc-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert created.status_code == 200
    user_id = created.json()["id"]

    response = client.patch(
        f"{API}/users/{user_id}",
        headers=admin_token_headers,
        json={"is_superuser": True},
    )
    assert response.status_code == 403


def test_ac_rbac_08_admin_cannot_modify_or_delete_superuser(
    client: TestClient,
    admin_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
) -> None:
    """AC-RBAC-08④：非 superuser 的 admin 修改/删除 is_superuser=true 账号 → 403。"""
    me = client.get(f"{API}/users/me", headers=superuser_token_headers)
    assert me.status_code == 200
    superuser_id = me.json()["id"]

    modified = client.patch(
        f"{API}/users/{superuser_id}",
        headers=admin_token_headers,
        json={"full_name": "hacked"},
    )
    assert modified.status_code == 403
    deleted = client.delete(f"{API}/users/{superuser_id}", headers=admin_token_headers)
    assert deleted.status_code == 403
