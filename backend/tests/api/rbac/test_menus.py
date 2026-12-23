"""AC-RBAC-12：菜单裁剪（§12 / §4.3）。

- 仅授予 role:read 的用户 menus 只含 dir:system → menu:role（API 仍可访问）；
- is_visible=false 的菜单不出现在 menus 但对应 API 仍可访问（测后恢复 is_visible）；
- 目录/菜单自身持码也可见。
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import api_permission_id

API = "/api/v1"


def _mk_user_with_role(
    client: TestClient, headers: dict[str, str], role_id: str
) -> dict[str, str]:
    """建随机用户绑定角色并登录，返回 headers。"""
    email = f"menu-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    created = client.post(
        f"{API}/users/", headers=headers, json={"email": email, "password": password}
    )
    assert created.status_code == 200
    assigned = client.put(
        f"{API}/users/{created.json()['id']}/roles",
        headers=headers,
        json={"role_ids": [role_id]},
    )
    assert assigned.status_code == 200
    login = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _flatten(menus: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flat: list[dict[str, Any]] = []
    for menu in menus:
        flat.append(menu)
        flat.extend(_flatten(menu.get("children", [])))
    return flat


def test_ac_rbac_12_role_read_menu_only(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-12①：仅 role:read → menus 恰为 dir:system → menu:role，API 可访问。"""
    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"menu-role-{uuid.uuid4().hex[:8]}",
            "name": "菜单角色",
            "permission_ids": [
                str(api_permission_id(client, superuser_token_headers, "role:read"))
            ],
        },
    )
    assert role.status_code == 201
    headers = _mk_user_with_role(client, superuser_token_headers, role.json()["id"])

    me = client.get(f"{API}/rbac/me", headers=headers)
    assert me.status_code == 200
    menus = _flatten(me.json()["menus"])
    assert [m["path"] for m in menus] == [None, "/rbac/roles"]
    assert {m["path"] for m in menus} == {None, "/rbac/roles"}

    roles_api = client.get(f"{API}/roles/", headers=headers)
    assert roles_api.status_code == 200


def test_ac_rbac_12_is_visible_false_hidden(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-12②：is_visible=false 不出现在 menus，API 仍 200（测后恢复）。"""
    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"menu-vis-{uuid.uuid4().hex[:8]}",
            "name": "可见性角色",
            "permission_ids": [
                str(api_permission_id(client, superuser_token_headers, "role:read"))
            ],
        },
    )
    assert role.status_code == 201
    headers = _mk_user_with_role(client, superuser_token_headers, role.json()["id"])

    permissions = client.get(f"{API}/permissions/", headers=superuser_token_headers)
    assert permissions.status_code == 200
    menu_role = next(p for p in permissions.json()["data"] if p["code"] == "menu:role")

    hidden = client.patch(
        f"{API}/permissions/{menu_role['id']}",
        headers=superuser_token_headers,
        json={"is_visible": False},
    )
    assert hidden.status_code == 200
    try:
        me = client.get(f"{API}/rbac/me", headers=headers)
        assert me.status_code == 200
        paths = {m["path"] for m in _flatten(me.json()["menus"])}
        assert "/rbac/roles" not in paths

        roles_api = client.get(f"{API}/roles/", headers=headers)
        assert roles_api.status_code == 200
    finally:
        client.patch(
            f"{API}/permissions/{menu_role['id']}",
            headers=superuser_token_headers,
            json={"is_visible": True},
        )


def test_ac_rbac_12_self_code_visible(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-12③：菜单自身持码也可见（menu:role 直授 → /rbac/roles 在 menus）。"""
    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"menu-self-{uuid.uuid4().hex[:8]}",
            "name": "自持码角色",
            "permission_ids": [
                str(api_permission_id(client, superuser_token_headers, "menu:role"))
            ],
        },
    )
    assert role.status_code == 201
    headers = _mk_user_with_role(client, superuser_token_headers, role.json()["id"])

    me = client.get(f"{API}/rbac/me", headers=headers)
    assert me.status_code == 200
    assert "/rbac/roles" in {m["path"] for m in _flatten(me.json()["menus"])}
