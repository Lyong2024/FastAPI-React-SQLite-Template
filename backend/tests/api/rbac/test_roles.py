"""AC-RBAC-04/05/06：角色 CRUD、权限分配与继承（§12 / §6.1）。

- 04：创建 201 / 重复 code 409 / 列表 q / PATCH / DELETE 自定义角色（用户绑定级联清理）；
- 05：PUT /roles/{id}/permissions 全量替换后同 token /rbac/me 立即生效；
- 06：parent 继承 effective = 自身 ∪ 父链；成环 400；删父后子 parent_id 置空且可用。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from tests.conftest import api_permission_id

API = "/api/v1"


def _create_user(
    client: TestClient, headers: dict[str, str], role_ids: list[str] | None = None
) -> tuple[str, str, str]:
    """随机用户（可选绑定角色 id 列表），返回 (email, password, user_id)。"""
    password = uuid.uuid4().hex
    email = f"role-{uuid.uuid4().hex}@example.com"
    created = client.post(
        f"{API}/users/", headers=headers, json={"email": email, "password": password}
    )
    assert created.status_code == 200
    user_id = created.json()["id"]
    if role_ids:
        assigned = client.put(
            f"{API}/users/{user_id}/roles",
            headers=headers,
            json={"role_ids": role_ids},
        )
        assert assigned.status_code == 200
    return email, password, user_id


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post(
        f"{API}/login/access-token",
        data={"username": email, "password": password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_ac_rbac_04_create_and_list(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-04①②：创建 201、重复 code 409、列表 q 命中。"""
    code = f"crud-{uuid.uuid4().hex[:8]}"
    created = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={"code": code, "name": "CRUD 角色", "data_scope": "SELF"},
    )
    assert created.status_code == 201
    assert created.json()["code"] == code

    dup = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={"code": code, "name": "重复"},
    )
    assert dup.status_code == 409
    assert dup.json()["detail"] == "Role code already exists"

    listed = client.get(
        f"{API}/roles/", params={"q": code}, headers=superuser_token_headers
    )
    assert listed.status_code == 200
    assert any(r["code"] == code for r in listed.json()["data"])


def test_ac_rbac_04_patch_and_delete(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-04③④：PATCH 改描述；DELETE 自定义角色 200 + 用户绑定级联清理。"""
    code = f"patch-{uuid.uuid4().hex[:8]}"
    created = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={"code": code, "name": "待改", "data_scope": "SELF"},
    )
    assert created.status_code == 201
    role_id = created.json()["id"]

    patched = client.patch(
        f"{API}/roles/{role_id}",
        headers=superuser_token_headers,
        json={"description": "改后描述", "data_scope": "DEPT"},
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "改后描述"

    email, password, _ = _create_user(client, superuser_token_headers, [str(role_id)])
    deleted = client.delete(f"{API}/roles/{role_id}", headers=superuser_token_headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"message": "Role deleted successfully"}

    gone = client.get(f"{API}/roles/{role_id}", headers=superuser_token_headers)
    assert gone.status_code == 404

    me = client.get(f"{API}/rbac/me", headers=_login_headers(client, email, password))
    assert me.status_code == 200
    assert all(r["id"] != role_id for r in me.json()["roles"])


def test_ac_rbac_04_delete_system_role_forbidden(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-04⑤：删除系统角色 → 400 系统角色不可删。"""
    roles = client.get(
        f"{API}/roles/", params={"q": "admin"}, headers=superuser_token_headers
    )
    assert roles.status_code == 200
    admin_role = next(r for r in roles.json()["data"] if r["code"] == "admin")
    response = client.delete(
        f"{API}/roles/{admin_role['id']}", headers=superuser_token_headers
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "System roles cannot be deleted"


def test_ac_rbac_05_permission_replace_takes_effect(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-05：PUT permissions 全量替换 → 同 token /rbac/me 立即变化。"""
    read_id = api_permission_id(client, superuser_token_headers, "item:read")
    create_id = api_permission_id(client, superuser_token_headers, "item:create")
    created = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"perm-{uuid.uuid4().hex[:8]}",
            "name": "权限角色",
            "permission_ids": [str(read_id)],
        },
    )
    assert created.status_code == 201
    role_id = created.json()["id"]

    email, password, _ = _create_user(client, superuser_token_headers, [str(role_id)])
    headers = _login_headers(client, email, password)

    me1 = client.get(f"{API}/rbac/me", headers=headers)
    assert "item:read" in me1.json()["permissions"]

    replaced = client.put(
        f"{API}/roles/{role_id}/permissions",
        headers=superuser_token_headers,
        json={"permission_ids": [str(create_id)]},
    )
    assert replaced.status_code == 200

    me2 = client.get(f"{API}/rbac/me", headers=headers)
    assert "item:read" not in me2.json()["permissions"]
    assert "item:create" in me2.json()["permissions"]


def test_ac_rbac_06_inheritance_effective(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-06：子角色 effective = 自身 ∪ 父链；成环/自引用 400。"""
    read_id = api_permission_id(client, superuser_token_headers, "item:read")
    create_id = api_permission_id(client, superuser_token_headers, "item:create")

    parent = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"inh-p-{uuid.uuid4().hex[:8]}",
            "name": "父",
            "permission_ids": [str(read_id)],
        },
    ).json()["id"]
    child = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"inh-c-{uuid.uuid4().hex[:8]}",
            "name": "子",
            "parent_id": str(parent),
            "permission_ids": [str(create_id)],
        },
    ).json()["id"]

    detail = client.get(f"{API}/roles/{child}", headers=superuser_token_headers)
    assert detail.status_code == 200
    assert detail.json()["parent_id"] == str(parent)
    perms = client.get(f"{API}/permissions/", headers=superuser_token_headers).json()
    id_to_code = {p["id"]: p["code"] for p in perms["data"]}
    effective_codes = {
        id_to_code[pid] for pid in detail.json()["effective_permission_ids"]
    }
    assert {"item:read", "item:create"} <= effective_codes

    cycle = client.patch(
        f"{API}/roles/{parent}",
        headers=superuser_token_headers,
        json={"parent_id": str(child)},
    )
    assert cycle.status_code == 400
    assert cycle.json()["detail"] == "Role hierarchy cycle detected"

    self_parent = client.patch(
        f"{API}/roles/{child}",
        headers=superuser_token_headers,
        json={"parent_id": str(child)},
    )
    assert self_parent.status_code == 400
    assert self_parent.json()["detail"] == "Role hierarchy cycle detected"


def test_ac_rbac_06_delete_parent_child_survives(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-06：删父 → 子 parent_id 置空且角色仍可用。"""
    read_id = api_permission_id(client, superuser_token_headers, "item:read")
    parent = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"del-p-{uuid.uuid4().hex[:8]}",
            "name": "父",
            "permission_ids": [str(read_id)],
        },
    ).json()["id"]
    child = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"del-c-{uuid.uuid4().hex[:8]}",
            "name": "子",
            "parent_id": str(parent),
        },
    ).json()["id"]

    deleted = client.delete(f"{API}/roles/{parent}", headers=superuser_token_headers)
    assert deleted.status_code == 200

    detail = client.get(f"{API}/roles/{child}", headers=superuser_token_headers)
    assert detail.status_code == 200
    assert detail.json()["parent_id"] is None
