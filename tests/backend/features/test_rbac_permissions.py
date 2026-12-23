"""后端功能测试：权限树（目录 / 菜单 / 按钮）与自定义权限 CRUD。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import API_V1, SYSTEM_PERMISSION_CODES


def _flatten_tree(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flat: list[dict[str, Any]] = []
    for node in nodes:
        flat.append(node)
        flat.extend(_flatten_tree(node.get("children") or []))
    return flat


def test_flat_list_and_tree_cover_system_catalog(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """系统权限目录 27 条：扁平列表与树结构一致。"""
    flat = app_client.get(f"{API_V1}/permissions/", headers=superuser_headers)
    assert flat.status_code == 200
    flat_data = flat.json()["data"]
    codes = {p["code"] for p in flat_data}
    assert set(SYSTEM_PERMISSION_CODES) <= codes
    assert flat.json()["count"] == len(flat_data)

    tree = app_client.get(f"{API_V1}/permissions/tree", headers=superuser_headers)
    assert tree.status_code == 200
    tree_nodes = tree.json()["data"]
    tree_codes = {n["code"] for n in _flatten_tree(tree_nodes)}
    assert set(SYSTEM_PERMISSION_CODES) <= tree_codes

    # 顶层目录 dir:system 下挂 4 个菜单节点
    root = next(n for n in tree_nodes if n["code"] == "dir:system")
    assert {c["code"] for c in root["children"]} == {
        "menu:role",
        "menu:permission",
        "menu:department",
        "menu:user-grant",
    }


def test_system_permission_structure_is_immutable(
    app_client: Any,
    superuser_headers: dict[str, str],
    permission_id_of: Callable[[str], str],
) -> None:
    """AC-RBAC-10：系统权限 code/type/parent_id 不可改、不可删。"""
    role_read_id = permission_id_of("role:read")

    for payload in (
        {"code": "role:renamed"},
        {"type": "menu"},
        {"parent_id": permission_id_of("dir:system")},
    ):
        response = app_client.patch(
            f"{API_V1}/permissions/{role_read_id}",
            headers=superuser_headers,
            json=payload,
        )
        assert response.status_code == 400
        assert (
            response.json()["detail"] == "System permission structure cannot be modified"
        )

    deleted = app_client.delete(
        f"{API_V1}/permissions/{role_read_id}", headers=superuser_headers
    )
    assert deleted.status_code == 400
    assert deleted.json()["detail"] == "System permissions cannot be deleted"


def test_custom_permission_crud_and_hierarchy_rules(
    app_client: Any,
    superuser_headers: dict[str, str],
    permission_id_of: Callable[[str], str],
) -> None:
    """自定义权限完整 CRUD；层级规则违规 → 400 `Invalid permission hierarchy`。"""
    # 层级违规：在 directory 下创建 button（button 只能挂在 menu/button 下）
    violation = app_client.post(
        f"{API_V1}/permissions/",
        headers=superuser_headers,
        json={
            "code": "bad:hierarchy",
            "name": "非法层级",
            "type": "button",
            "parent_id": permission_id_of("dir:system"),
        },
    )
    assert violation.status_code == 400
    assert violation.json()["detail"] == "Invalid permission hierarchy"

    # 自定义目录
    directory = app_client.post(
        f"{API_V1}/permissions/",
        headers=superuser_headers,
        json={"code": "dir:report", "name": "报表中心", "type": "directory"},
    )
    assert directory.status_code == 201, directory.text
    directory_id = directory.json()["id"]

    # 自定义菜单挂在该目录下
    menu = app_client.post(
        f"{API_V1}/permissions/",
        headers=superuser_headers,
        json={
            "code": "menu:report-view",
            "name": "报表查看",
            "type": "menu",
            "parent_id": directory_id,
            "path": "/reports",
        },
    )
    assert menu.status_code == 201, menu.text
    menu_id = menu.json()["id"]

    # 有子节点不可删除
    blocked = app_client.delete(
        f"{API_V1}/permissions/{directory_id}", headers=superuser_headers
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Permission has children"

    # 编辑展示字段
    renamed = app_client.patch(
        f"{API_V1}/permissions/{menu_id}",
        headers=superuser_headers,
        json={"name": "报表查看（改名）"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "报表查看（改名）"

    # 先删子再删父
    assert (
        app_client.delete(
            f"{API_V1}/permissions/{menu_id}", headers=superuser_headers
        ).status_code
        == 200
    )
    assert (
        app_client.delete(
            f"{API_V1}/permissions/{directory_id}", headers=superuser_headers
        ).status_code
        == 200
    )
