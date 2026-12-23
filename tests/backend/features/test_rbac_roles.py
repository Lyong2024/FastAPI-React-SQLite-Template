"""后端功能测试：RBAC 角色管理（CRUD / 层级继承 / 权限分配 / 系统保护）。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import API_V1


def test_builtin_roles_present_with_expected_scopes(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """内置三角色存在且数据范围符合 §4.4 授权矩阵。"""
    response = app_client.get(f"{API_V1}/roles/", headers=superuser_headers)
    assert response.status_code == 200
    roles = {r["code"]: r for r in response.json()["data"]}

    assert {"super_admin", "admin", "user"} <= set(roles)
    assert roles["super_admin"]["data_scope"] == "ALL"
    assert roles["admin"]["data_scope"] == "DEPT_AND_BELOW"
    assert roles["user"]["data_scope"] == "SELF"
    assert all(roles[code]["is_system"] for code in ("super_admin", "admin", "user"))


def test_role_create_duplicate_and_invalid_code(
    app_client: Any,
    superuser_headers: dict[str, str],
    make_role: Callable[..., dict[str, Any]],
) -> None:
    """创建角色：201；重复 code → 409；非法 code → 400。"""
    created = make_role(name="功能测试角色", permission_codes=["item:read"])
    assert created["raw"]["code"] == created["code"]
    assert created["raw"]["is_system"] is False

    duplicate = app_client.post(
        f"{API_V1}/roles/",
        headers=superuser_headers,
        json={"code": created["code"], "name": "重复角色"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Role code already exists"

    invalid = app_client.post(
        f"{API_V1}/roles/",
        headers=superuser_headers,
        json={"code": "Invalid Code!", "name": "非法"},
    )
    assert invalid.status_code == 400


def test_role_hierarchy_inheritance_and_cycle_guard(
    app_client: Any,
    superuser_headers: dict[str, str],
    make_role: Callable[..., dict[str, Any]],
) -> None:
    """AC-RBAC-06：子角色 effective = 自身 ∪ 父链；成环 / 自引用 → 400。"""
    parent = make_role(permission_codes=["item:read"])
    child = make_role(permission_codes=["item:create"], parent_id=parent["id"])

    detail = app_client.get(
        f"{API_V1}/roles/{child['id']}", headers=superuser_headers
    )
    assert detail.status_code == 200
    assert detail.json()["parent_id"] == parent["id"]

    permissions = app_client.get(
        f"{API_V1}/permissions/", headers=superuser_headers
    ).json()["data"]
    id_to_code = {p["id"]: p["code"] for p in permissions}
    effective_codes = {
        id_to_code[pid] for pid in detail.json()["effective_permission_ids"]
    }
    assert {"item:read", "item:create"} <= effective_codes

    # 成环：把父角色的父级设为它的子角色
    cycle = app_client.patch(
        f"{API_V1}/roles/{parent['id']}",
        headers=superuser_headers,
        json={"parent_id": child["id"]},
    )
    assert cycle.status_code == 400
    assert cycle.json()["detail"] == "Role hierarchy cycle detected"

    # 自引用
    self_parent = app_client.patch(
        f"{API_V1}/roles/{parent['id']}",
        headers=superuser_headers,
        json={"parent_id": parent["id"]},
    )
    assert self_parent.status_code == 400
    assert self_parent.json()["detail"] == "Role hierarchy cycle detected"


def test_system_roles_are_protected(
    app_client: Any,
    superuser_headers: dict[str, str],
    role_id_of: Callable[[str], str],
) -> None:
    """系统角色：不可删；super_admin 不可改权限 / 数据范围。"""
    admin_id = role_id_of("admin")
    super_admin_id = role_id_of("super_admin")

    deleted = app_client.delete(f"{API_V1}/roles/{admin_id}", headers=superuser_headers)
    assert deleted.status_code == 400
    assert deleted.json()["detail"] == "System roles cannot be deleted"

    patched = app_client.patch(
        f"{API_V1}/roles/{super_admin_id}",
        headers=superuser_headers,
        json={"data_scope": "SELF"},
    )
    assert patched.status_code == 400
    assert patched.json()["detail"] == "Super admin role cannot be modified"

    replaced = app_client.put(
        f"{API_V1}/roles/{super_admin_id}/permissions",
        headers=superuser_headers,
        json={"permission_ids": []},
    )
    assert replaced.status_code == 400
    assert replaced.json()["detail"] == "Super admin permissions cannot be modified"

    scope = app_client.put(
        f"{API_V1}/roles/{super_admin_id}/data-scope",
        headers=superuser_headers,
        json={"data_scope": "ALL", "department_ids": []},
    )
    assert scope.status_code == 400
    assert scope.json()["detail"] == "Super admin data scope cannot be modified"


def test_permission_replace_takes_effect_immediately(
    app_client: Any,
    superuser_headers: dict[str, str],
    make_role: Callable[..., dict[str, Any]],
    create_account: Callable[..., dict[str, Any]],
    assign_roles: Callable[..., Any],
    login: Callable[[str, str], dict[str, str]],
    permission_id_of: Callable[[str], str],
) -> None:
    """AC-RBAC-05：全量替换角色权限后，同一令牌下一次 /rbac/me 立即反映新权限。"""
    role = make_role(permission_codes=["item:read"])
    account = create_account()
    assign_roles(account["id"], [role["id"]])
    headers = login(account["email"], account["password"])

    first = app_client.get(f"{API_V1}/rbac/me", headers=headers)
    assert first.status_code == 200
    assert sorted(first.json()["permissions"]) == ["item:read"]

    replaced = app_client.put(
        f"{API_V1}/roles/{role['id']}/permissions",
        headers=superuser_headers,
        json={
            "permission_ids": [
                permission_id_of("item:read"),
                permission_id_of("item:create"),
            ]
        },
    )
    assert replaced.status_code == 200

    second = app_client.get(f"{API_V1}/rbac/me", headers=headers)
    assert second.status_code == 200
    assert sorted(second.json()["permissions"]) == ["item:create", "item:read"]
