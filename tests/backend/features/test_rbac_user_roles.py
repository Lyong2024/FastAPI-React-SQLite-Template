"""后端功能测试：用户-角色分配、默认角色绑定与防提权。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import API_V1


def _role_codes_of(app_client: Any, headers: dict[str, str], user_id: str) -> set[str]:
    response = app_client.get(f"{API_V1}/users/{user_id}/roles", headers=headers)
    assert response.status_code == 200, response.text
    return {role["code"] for role in response.json()["roles"]}


def test_new_user_is_bound_to_default_user_role(
    app_client: Any,
    superuser_headers: dict[str, str],
    create_account: Callable[..., dict[str, Any]],
) -> None:
    """AC-RBAC-09：经 POST /users/ 与 /users/signup 创建的用户自动绑定 user 角色。"""
    account = create_account()
    assert _role_codes_of(app_client, superuser_headers, account["id"]) == {"user"}

    signup_email = f"signup-{account['id'][:8]}@example.com"
    signup = app_client.post(
        f"{API_V1}/users/signup",
        json={"email": signup_email, "password": "Signup-pass-123"},
    )
    assert signup.status_code == 200, signup.text
    signup_id = signup.json()["id"]
    assert _role_codes_of(app_client, superuser_headers, signup_id) == {"user"}


def test_assign_admin_role_grants_user_management_access(
    app_client: Any,
    superuser_headers: dict[str, str],
    create_account: Callable[..., dict[str, Any]],
    assign_roles: Callable[..., Any],
    login: Callable[[str, str], dict[str, str]],
    role_id_of: Callable[[str], str],
) -> None:
    """分配 admin 角色后：可访问 /users/，/rbac/me 反映 admin 授权矩阵。"""
    account = create_account()
    assign_roles(account["id"], ["admin"])
    headers = login(account["email"], account["password"])

    users = app_client.get(f"{API_V1}/users/", headers=headers)
    assert users.status_code == 200

    me = app_client.get(f"{API_V1}/rbac/me", headers=headers)
    assert me.status_code == 200
    permissions = set(me.json()["permissions"])
    assert {"user:read", "user:assign-role", "role:read", "department:read"} <= permissions
    assert "permission:create" not in permissions  # admin 不含权限目录维护
    assert {r["code"] for r in me.json()["roles"]} == {"admin"}
    assert me.json()["data_scope"]["allow_all"] is False


def test_privilege_escalation_is_blocked(
    app_client: Any,
    superuser_headers: dict[str, str],
    create_account: Callable[..., dict[str, Any]],
    assign_roles: Callable[..., Any],
    login: Callable[[str, str], dict[str, str]],
    role_id_of: Callable[[str], str],
) -> None:
    """AC-RBAC-08：非 superuser 的 admin 不能分配 super_admin、不能动超管账号与 super_admin 角色。"""
    admin_account = create_account()
    assign_roles(admin_account["id"], ["admin"])
    admin_headers = login(admin_account["email"], admin_account["password"])

    target = create_account()
    super_admin_role_id = role_id_of("super_admin")
    superuser_me = app_client.get(f"{API_V1}/users/me", headers=superuser_headers).json()

    # 1) 不能给用户分配 super_admin 角色
    promote = app_client.put(
        f"{API_V1}/users/{target['id']}/roles",
        headers=admin_headers,
        json={"role_ids": [super_admin_role_id]},
    )
    assert promote.status_code == 403
    assert promote.json()["detail"] == "The user doesn't have enough privileges"

    # 2) 不能通过 PATCH 传 is_superuser
    flag = app_client.patch(
        f"{API_V1}/users/{target['id']}",
        headers=admin_headers,
        json={"is_superuser": True},
    )
    assert flag.status_code == 403

    # 3) 不能修改 / 删除 superuser 账号
    modify_super = app_client.patch(
        f"{API_V1}/users/{superuser_me['id']}",
        headers=admin_headers,
        json={"full_name": "hacked"},
    )
    assert modify_super.status_code == 403
    delete_super = app_client.delete(
        f"{API_V1}/users/{superuser_me['id']}", headers=admin_headers
    )
    assert delete_super.status_code == 403

    # 4) 不能触碰 super_admin 角色
    touch_role = app_client.patch(
        f"{API_V1}/roles/{super_admin_role_id}",
        headers=admin_headers,
        json={"name": "hacked"},
    )
    assert touch_role.status_code == 400


def test_user_search_and_department_filter(
    app_client: Any,
    superuser_headers: dict[str, str],
    create_account: Callable[..., dict[str, Any]],
) -> None:
    """AC-RBAC-13：GET /users/?q= 过滤正确且 count 同步。"""
    account = create_account(full_name="Functional Searchable")
    filtered = app_client.get(
        f"{API_V1}/users/",
        headers=superuser_headers,
        params={"q": account["email"]},
    )
    assert filtered.status_code == 200
    data = filtered.json()
    assert data["count"] == 1
    assert data["data"][0]["email"] == account["email"]
