"""后端功能测试：部门树（物化路径 / 子树移动 / 删除保护）。"""

from __future__ import annotations

import uuid
from typing import Any

from tests.conftest import API_V1


def _create_department(
    client: Any,
    headers: dict[str, str],
    *,
    name: str,
    code: str | None = None,
    parent_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"name": name, "code": code or f"dept-{uuid.uuid4().hex[:8]}"}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    response = client.post(f"{API_V1}/departments/", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_department_path_and_tree(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """创建部门自动生成物化路径（根 /id/，子 父路径+id/）；树接口包含层级。"""
    root = _create_department(app_client, superuser_headers, name="功能测试总部")
    child = _create_department(
        app_client, superuser_headers, name="功能测试研发部", parent_id=root["id"]
    )

    assert root["path"] == f"/{root['id']}/"
    assert child["path"] == f"/{root['id']}/{child['id']}/"

    tree = app_client.get(f"{API_V1}/departments/tree", headers=superuser_headers)
    assert tree.status_code == 200
    root_node = next(n for n in tree.json()["data"] if n["id"] == root["id"])
    child_ids = {c["id"] for c in root_node["children"]}
    assert child["id"] in child_ids


def test_department_move_rewrites_subtree_paths(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """移动子部门到另一根：整棵子树的 path 前缀被重写；不能移入自身子树。"""
    root_a = _create_department(app_client, superuser_headers, name="功能测试 A")
    root_b = _create_department(app_client, superuser_headers, name="功能测试 B")
    child = _create_department(
        app_client, superuser_headers, name="A 的子部门", parent_id=root_a["id"]
    )
    grandchild = _create_department(
        app_client, superuser_headers, name="A 的孙部门", parent_id=child["id"]
    )

    moved = app_client.patch(
        f"{API_V1}/departments/{child['id']}",
        headers=superuser_headers,
        json={"parent_id": root_b["id"]},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["path"] == f"/{root_b['id']}/{child['id']}/"

    reloaded = app_client.get(
        f"{API_V1}/departments/{grandchild['id']}", headers=superuser_headers
    )
    assert reloaded.status_code == 200
    assert (
        reloaded.json()["path"]
        == f"/{root_b['id']}/{child['id']}/{grandchild['id']}/"
    )

    # 把 root_a 移到它曾经的下级链路之外？——移入自身子树必须 400
    bad = app_client.patch(
        f"{API_V1}/departments/{root_b['id']}",
        headers=superuser_headers,
        json={"parent_id": grandchild["id"]},
    )
    assert bad.status_code == 400
    assert bad.json()["detail"] == "Cannot move department into its own subtree"


def test_department_delete_protection(
    app_client: Any,
    superuser_headers: dict[str, str],
    create_account: Any,
    login: Any,
) -> None:
    """有子部门 / 有用户 → 409；移除引用后可删除成功。"""
    root = _create_department(app_client, superuser_headers, name="功能测试删除父")
    child = _create_department(
        app_client, superuser_headers, name="功能测试删除子", parent_id=root["id"]
    )

    blocked = app_client.delete(
        f"{API_V1}/departments/{root['id']}", headers=superuser_headers
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Department has children"

    # 把用户归属到子部门 → 删除子部门被拒（Department has users）
    account = create_account()
    patched = app_client.patch(
        f"{API_V1}/users/{account['id']}",
        headers=superuser_headers,
        json={"department_id": child["id"]},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["department_id"] == child["id"]

    with_users = app_client.delete(
        f"{API_V1}/departments/{child['id']}", headers=superuser_headers
    )
    assert with_users.status_code == 409
    assert with_users.json()["detail"] == "Department has users"

    # 移除用户归属后可删除子部门
    cleared = app_client.patch(
        f"{API_V1}/users/{account['id']}",
        headers=superuser_headers,
        json={"department_id": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["department_id"] is None

    deleted = app_client.delete(
        f"{API_V1}/departments/{child['id']}", headers=superuser_headers
    )
    assert deleted.status_code == 200
    assert deleted.json()["message"] == "Department deleted successfully"
