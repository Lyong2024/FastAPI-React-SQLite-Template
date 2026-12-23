"""AC-RBAC-11：部门（§12 / §6.1）。

- 创建自动生成 path（根 `/id/`，子 `父path + id/`）；
- 移动后整个子树 path 前缀重写（DEPT_AND_BELOW 查询验证功能）；
- 移入自身子树 400；删除有子部门/有用户 → 409；无引用删除成功且 role_department 级联清理。
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.conftest import api_permission_id

API = "/api/v1"


def _mk_dept(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    parent: str | None = None,
) -> str:
    response = client.post(
        f"{API}/departments/",
        headers=headers,
        json={
            "name": name,
            "code": f"dept-{uuid.uuid4().hex[:8]}",
            "parent_id": parent,
        },
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def _dept_path(client: TestClient, headers: dict[str, str], dept_id: str) -> str:
    response = client.get(f"{API}/departments/{dept_id}", headers=headers)
    assert response.status_code == 200
    return str(response.json()["path"])


def test_ac_rbac_11_path_generation(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-11①：根 path=/id/，子 path=父path+id/。"""
    root = _mk_dept(client, superuser_token_headers, "根")
    child = _mk_dept(client, superuser_token_headers, "子", parent=root)

    assert _dept_path(client, superuser_token_headers, root) == f"/{root}/"
    assert _dept_path(client, superuser_token_headers, child) == f"/{root}/{child}/"


def test_ac_rbac_11_move_rewrites_subtree(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-11②：移动 A 到根下 → B/C 子树 path 重写，DEPT_AND_BELOW 功能验证。"""
    root = _mk_dept(client, superuser_token_headers, "根")
    a = _mk_dept(client, superuser_token_headers, "A", parent=root)
    b = _mk_dept(client, superuser_token_headers, "B", parent=a)
    c = _mk_dept(client, superuser_token_headers, "C", parent=b)

    moved = client.patch(
        f"{API}/departments/{a}",
        headers=superuser_token_headers,
        json={"parent_id": None},
    )
    assert moved.status_code == 200

    assert _dept_path(client, superuser_token_headers, a) == f"/{a}/"
    assert _dept_path(client, superuser_token_headers, b) == f"/{a}/{b}/"
    assert _dept_path(client, superuser_token_headers, c) == f"/{a}/{b}/{c}/"

    # DEPT_AND_BELOW 功能验证：根用户挂 A 子树部门 → A 子树 Items 可见
    password = uuid.uuid4().hex
    email = f"dept-{uuid.uuid4().hex}@example.com"
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert created.status_code == 200
    user_id = created.json()["id"]
    client.patch(
        f"{API}/users/{user_id}",
        headers=superuser_token_headers,
        json={"department_id": a},
    )
    login = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert login.status_code == 200
    item_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    item_ids = []
    for _ in (a, b, c):
        response = client.post(
            f"{API}/items/",
            headers=item_headers,
            json={"title": "t", "description": "d"},
        )
        assert response.status_code == 200
        item_ids.append(response.json()["id"])

    permission_ids = [
        str(api_permission_id(client, superuser_token_headers, code))
        for code in ("item:read", "item:create", "item:update", "item:delete")
    ]
    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"dept-role-{uuid.uuid4().hex[:8]}",
            "name": "部门角色",
            "data_scope": "DEPT_AND_BELOW",
            "permission_ids": permission_ids,
        },
    )
    assert role.status_code == 201
    assign = client.put(
        f"{API}/users/{user_id}/roles",
        headers=superuser_token_headers,
        json={"role_ids": [str(role.json()["id"])]},
    )
    assert assign.status_code == 200

    listed = client.get(
        f"{API}/items/",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert listed.status_code == 200
    visible = {item["id"] for item in listed.json()["data"]}
    assert set(item_ids) <= visible


def test_ac_rbac_11_move_into_own_subtree(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-11③：移入自身子树 → 400。"""
    a = _mk_dept(client, superuser_token_headers, "A")
    b = _mk_dept(client, superuser_token_headers, "B", parent=a)
    c = _mk_dept(client, superuser_token_headers, "C", parent=b)

    response = client.patch(
        f"{API}/departments/{a}", headers=superuser_token_headers, json={"parent_id": c}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot move department into its own subtree"


def test_ac_rbac_11_delete_conflicts(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-11④：有子部门 → 409；有用户 → 409。"""
    a = _mk_dept(client, superuser_token_headers, "A")
    _mk_dept(client, superuser_token_headers, "B", parent=a)

    with_children = client.delete(
        f"{API}/departments/{a}", headers=superuser_token_headers
    )
    assert with_children.status_code == 409
    assert with_children.json()["detail"] == "Department has children"

    b = _mk_dept(client, superuser_token_headers, "C")
    password = uuid.uuid4().hex
    email = f"dept-{uuid.uuid4().hex}@example.com"
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert created.status_code == 200
    client.patch(
        f"{API}/users/{created.json()['id']}",
        headers=superuser_token_headers,
        json={"department_id": b},
    )
    with_users = client.delete(
        f"{API}/departments/{b}", headers=superuser_token_headers
    )
    assert with_users.status_code == 409
    assert with_users.json()["detail"] == "Department has users"


def test_ac_rbac_11_clean_delete_cascade(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-11⑤：无引用删除成功，role_department 级联清理。"""
    dept = _mk_dept(client, superuser_token_headers, "孤立部门")
    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"dept-cascade-{uuid.uuid4().hex[:8]}",
            "name": "级联角色",
            "data_scope": "CUSTOM",
            "department_ids": [dept],
        },
    )
    assert role.status_code == 201
    role_id = role.json()["id"]

    detail = client.get(f"{API}/roles/{role_id}", headers=superuser_token_headers)
    assert dept in detail.json()["department_ids"]

    deleted = client.delete(
        f"{API}/departments/{dept}", headers=superuser_token_headers
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"message": "Department deleted successfully"}

    detail_after = client.get(f"{API}/roles/{role_id}", headers=superuser_token_headers)
    assert dept not in detail_after.json()["department_ids"]


@pytest.mark.parametrize("scope", ["ALL", "SELF"])
def test_ac_rbac_11_data_scope_update(
    scope: str, client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-11 附带：PUT data-scope 切换（ALL/SELF 清空部门绑定）。"""
    dept = _mk_dept(client, superuser_token_headers, f"scope-{scope}")
    role = client.post(
        f"{API}/roles/",
        headers=superuser_token_headers,
        json={
            "code": f"ds-{uuid.uuid4().hex[:8]}",
            "name": "范围",
            "data_scope": "CUSTOM",
            "department_ids": [dept],
        },
    )
    assert role.status_code == 201
    role_id = role.json()["id"]

    updated = client.put(
        f"{API}/roles/{role_id}/data-scope",
        headers=superuser_token_headers,
        json={"data_scope": scope, "department_ids": []},
    )
    assert updated.status_code == 200
    assert updated.json()["department_ids"] == []
