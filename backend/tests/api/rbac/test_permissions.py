"""AC-RBAC-10：权限树（§12 / §4.3）。

- /permissions/ 扁平与 /permissions/tree 树一致，27 条系统码齐全；
- 系统权限 code/type/parent_id 不可改（400），不可删（400）；
- 自定义权限 CRUD 成功，button 父必须为 menu/button（否则 400）；
- 删除有子节点权限 → 409；被角色引用的权限删除后级联清理。
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import SYSTEM_PERMISSION_CODES

API = "/api/v1"


def _flat_codes(nodes: list[dict[str, Any]]) -> set[str]:
    """权限树扁平化取 code 集合。"""
    codes: set[str] = set()
    for node in nodes:
        codes.add(node["code"])
        codes |= _flat_codes(node.get("children", []))
    return codes


def test_ac_rbac_10_flat_tree_consistent(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-10①：扁平列表与树 code 集合一致，27 条系统码齐全。"""
    flat = client.get(f"{API}/permissions/", headers=superuser_token_headers)
    tree = client.get(f"{API}/permissions/tree", headers=superuser_token_headers)
    assert flat.status_code == 200
    assert tree.status_code == 200
    flat_codes = {p["code"] for p in flat.json()["data"]}
    assert flat_codes == _flat_codes(tree.json()["data"])
    assert set(SYSTEM_PERMISSION_CODES) <= flat_codes


def test_ac_rbac_10_system_structure_immutable(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-10②：系统权限 code/type/parent_id 改 → 400，删 → 400。"""
    permissions = client.get(f"{API}/permissions/", headers=superuser_token_headers)
    assert permissions.status_code == 200
    role_perm = next(p for p in permissions.json()["data"] if p["code"] == "role:read")

    other = next(p for p in permissions.json()["data"] if p["code"] != "role:read")
    payloads = {
        "code": {"code": "hack:code"},
        "type": {"type": "menu"},
        "parent_id": {"parent_id": other["id"]},
    }
    for payload in payloads.values():
        response = client.patch(
            f"{API}/permissions/{role_perm['id']}",
            headers=superuser_token_headers,
            json=payload,
        )
        assert response.status_code == 400
        assert (
            response.json()["detail"]
            == "System permission structure cannot be modified"
        )

    deleted = client.delete(
        f"{API}/permissions/{role_perm['id']}", headers=superuser_token_headers
    )
    assert deleted.status_code == 400
    assert deleted.json()["detail"] == "System permissions cannot be deleted"


def test_ac_rbac_10_custom_crud(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-10③：自定义权限创建/更新/删除成功。"""
    code = f"custom-{uuid.uuid4().hex[:8]}"
    created = client.post(
        f"{API}/permissions/",
        headers=superuser_token_headers,
        json={"code": code, "name": "自定义", "type": "button"},
    )
    assert created.status_code == 201
    assert created.json()["is_system"] is False
    perm_id = created.json()["id"]

    patched = client.patch(
        f"{API}/permissions/{perm_id}",
        headers=superuser_token_headers,
        json={"name": "改名"},
    )
    assert patched.status_code == 200

    deleted = client.delete(
        f"{API}/permissions/{perm_id}", headers=superuser_token_headers
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"message": "Permission deleted successfully"}


def test_ac_rbac_10_button_parent_must_be_menu(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-10④：button 父为目录 → 400 层级非法。"""
    permissions = client.get(f"{API}/permissions/", headers=superuser_token_headers)
    assert permissions.status_code == 200
    dir_node = next(p for p in permissions.json()["data"] if p["code"] == "dir:system")

    response = client.post(
        f"{API}/permissions/",
        headers=superuser_token_headers,
        json={
            "code": f"bad-{uuid.uuid4().hex[:8]}",
            "name": "非法按钮",
            "type": "button",
            "parent_id": str(dir_node["id"]),
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid permission hierarchy"


def test_ac_rbac_10_delete_with_children_conflict(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-10⑤：删除有子节点的权限 → 409。"""
    menu = client.post(
        f"{API}/permissions/",
        headers=superuser_token_headers,
        json={"code": f"pm-{uuid.uuid4().hex[:8]}", "name": "父菜单", "type": "menu"},
    )
    assert menu.status_code == 201
    child = client.post(
        f"{API}/permissions/",
        headers=superuser_token_headers,
        json={
            "code": f"pb-{uuid.uuid4().hex[:8]}",
            "name": "子按钮",
            "type": "button",
            "parent_id": str(menu.json()["id"]),
        },
    )
    assert child.status_code == 201

    response = client.delete(
        f"{API}/permissions/{menu.json()['id']}", headers=superuser_token_headers
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Permission has children"

    client.delete(
        f"{API}/permissions/{child.json()['id']}", headers=superuser_token_headers
    )


def test_ac_rbac_10_referenced_permission_cascade(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-10⑥：删除被角色引用的权限 → role_permission 级联清理。"""
    perm = client.post(
        f"{API}/permissions/",
        headers=superuser_token_headers,
        json={
            "code": f"ref-{uuid.uuid4().hex[:8]}",
            "name": "被引用",
            "type": "button",
        },
    )
    assert perm.status_code == 201
    perm_id = perm.json()["id"]

    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"ref-role-{uuid.uuid4().hex[:8]}",
            "name": "引用角色",
            "permission_ids": [str(perm_id)],
        },
    )
    assert role.status_code == 201
    role_id = role.json()["id"]

    detail_before = client.get(
        f"{API}/roles/{role_id}", headers=superuser_token_headers
    )
    assert str(perm_id) in detail_before.json()["effective_permission_ids"]

    deleted = client.delete(
        f"{API}/permissions/{perm_id}", headers=superuser_token_headers
    )
    assert deleted.status_code == 200

    detail_after = client.get(f"{API}/roles/{role_id}", headers=superuser_token_headers)
    assert str(perm_id) not in detail_after.json()["effective_permission_ids"]
