"""AC-RBAC-02：/rbac/me 权限聚合视图（§12 / §6.1）。

- 普通用户（user 角色，SELF）：permissions 恰为 item 四项，menus 为空；
- admin 角色（非 superuser）：4 个菜单叶路径，权限不含 permission 写操作；
- superuser：is_superuser=True，permissions 放行一切，菜单为完整目录树。
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import MENU_LEAF_PATHS, SYSTEM_PERMISSION_CODES

API = "/api/v1"


def _flatten_menus(menus: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """菜单树扁平化（含自身与全部子孙）。"""
    flat: list[dict[str, Any]] = []
    for menu in menus:
        flat.append(menu)
        flat.extend(_flatten_menus(menu.get("children", [])))
    return flat


def test_ac_rbac_02_normal_user_permissions_and_menus(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-02①：普通用户 permissions 恰为 item 四项，menus 为空，SELF 范围。"""
    response = client.get(f"{API}/rbac/me", headers=normal_user_token_headers)
    assert response.status_code == 200
    body = response.json()
    assert sorted(body["permissions"]) == [
        "item:create",
        "item:delete",
        "item:read",
        "item:update",
    ]
    assert body["menus"] == []
    assert body["data_scope"] == {
        "allow_all": False,
        "department_ids": [],
        "include_self": True,
    }


def test_ac_rbac_02_admin_menu_and_permissions(
    client: TestClient, admin_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-02②：admin 用户菜单含 4 叶路径，权限不含 permission 写操作。"""
    response = client.get(f"{API}/rbac/me", headers=admin_token_headers)
    assert response.status_code == 200
    body = response.json()
    menu_paths = {menu["path"] for menu in _flatten_menus(body["menus"])}
    assert set(MENU_LEAF_PATHS) <= menu_paths
    assert {"permission:create", "permission:update", "permission:delete"}.isdisjoint(
        body["permissions"]
    )


def test_ac_rbac_02_superuser_full_access(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-02③：superuser 权限放行一切（["*"] 或超集），菜单含全部 4 叶路径。"""
    response = client.get(f"{API}/rbac/me", headers=superuser_token_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["is_superuser"] is True
    assert body["permissions"] == ["*"] or set(SYSTEM_PERMISSION_CODES) <= set(
        body["permissions"]
    )
    assert body["data_scope"]["allow_all"] is True
    menu_paths = {menu["path"] for menu in _flatten_menus(body["menus"])}
    assert set(MENU_LEAF_PATHS) <= menu_paths
