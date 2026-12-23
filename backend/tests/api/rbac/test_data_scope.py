"""AC-RBAC-07：数据范围（§12 / §4.5 / §6.1）。

部门树夹具：总部 → 研发部 → 前端组；市场部（总部子部门）。
对 ALL / DEPT_AND_BELOW / DEPT / SELF / CUSTOM（{市场部}）逐一断言列表集合；
详情越权 403、更新越权 403、删除越权 404；多角色并集；无角色为空；superuser 全量。
"""

from __future__ import annotations

import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import api_assign_roles, api_permission_id

API = "/api/v1"

ITEM_CODES = ("item:read", "item:create", "item:update", "item:delete")


def _mk_user(
    client: TestClient, headers: dict[str, str], dept_id: str | None = None
) -> tuple[str, str, str]:
    """随机用户（可选挂部门），返回 (email, password, user_id)。"""
    password = uuid.uuid4().hex
    email = f"scope-{uuid.uuid4().hex}@example.com"
    created = client.post(
        f"{API}/users/", headers=headers, json={"email": email, "password": password}
    )
    assert created.status_code == 200
    user_id = str(created.json()["id"])
    if dept_id:
        patched = client.patch(
            f"{API}/users/{user_id}", headers=headers, json={"department_id": dept_id}
        )
        assert patched.status_code == 200
    return email, password, user_id


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _mk_dept(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    code: str,
    parent: str | None = None,
) -> str:
    """随机部门，返回 id。"""
    response = client.post(
        f"{API}/departments/",
        headers=headers,
        json={
            "name": name,
            "code": f"{code}-{uuid.uuid4().hex[:8]}",
            "parent_id": parent,
        },
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def _mk_role(
    client: TestClient,
    headers: dict[str, str],
    data_scope: str,
    permission_codes: tuple[str, ...] = ITEM_CODES,
    department_ids: list[str] | None = None,
) -> str:
    """随机范围角色，返回 role_id。"""
    permission_ids = [
        str(api_permission_id(client, headers, code)) for code in permission_codes
    ]
    created = client.post(
        f"{API}/roles/",
        headers=headers,
        json={
            "code": f"scope-{uuid.uuid4().hex[:8]}",
            "name": "范围角色",
            "data_scope": data_scope,
            "permission_ids": permission_ids,
            "department_ids": department_ids,
        },
    )
    assert created.status_code == 201
    return str(created.json()["id"])


def _assign(
    client: TestClient, headers: dict[str, str], user_id: str, role_ids: list[str]
) -> None:
    response = client.put(
        f"{API}/users/{user_id}/roles", headers=headers, json={"role_ids": role_ids}
    )
    assert response.status_code == 200


def _mk_item(client: TestClient, headers: dict[str, str], title: str) -> str:
    response = client.post(
        f"{API}/items/", headers=headers, json={"title": title, "description": "d"}
    )
    assert response.status_code == 200
    return str(response.json()["id"])


def _list_ids(client: TestClient, headers: dict[str, str]) -> set[str]:
    response = client.get(f"{API}/items/", headers=headers)
    assert response.status_code == 200
    return {str(item["id"]) for item in response.json()["data"]}


@pytest.fixture()
def scope_fixture(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> Generator[dict[str, Any]]:
    """部门树 + 每部门一个用户/一条 Item，yield 夹具 dict（depts/users/items）。"""
    dept_root = _mk_dept(client, superuser_token_headers, "总部", "hq")
    dept_rd = _mk_dept(
        client, superuser_token_headers, "研发部", "rd", parent=dept_root
    )
    dept_fe = _mk_dept(client, superuser_token_headers, "前端组", "fe", parent=dept_rd)
    dept_mkt = _mk_dept(
        client, superuser_token_headers, "市场部", "mkt", parent=dept_root
    )

    fixture: dict[str, Any] = {
        "depts": {"root": dept_root, "rd": dept_rd, "fe": dept_fe, "mkt": dept_mkt},
        "users": {},
        "items": {},
    }
    for key in ("root", "rd", "fe", "mkt"):
        email, password, user_id = _mk_user(
            client, superuser_token_headers, fixture["depts"][key]
        )
        fixture["users"][key] = (email, password, user_id)
        fixture["items"][key] = _mk_item(
            client, _login(client, email, password), f"item-{key}"
        )
    yield fixture


def test_ac_rbac_07_all_sees_everything(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07①：ALL 角色看到全量 Items。"""
    role_id = _mk_role(client, superuser_token_headers, "ALL")
    email, password, user_id = scope_fixture["users"]["fe"]
    _assign(client, superuser_token_headers, user_id, [role_id])
    assert set(scope_fixture["items"].values()) <= _list_ids(
        client, _login(client, email, password)
    )


def test_ac_rbac_07_dept_and_below(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07②：DEPT_AND_BELOW 见本部门及子部门，不见父级/市场部。"""
    role_id = _mk_role(client, superuser_token_headers, "DEPT_AND_BELOW")
    email, password, user_id = scope_fixture["users"]["rd"]
    _assign(client, superuser_token_headers, user_id, [role_id])
    visible = _list_ids(client, _login(client, email, password))
    items = scope_fixture["items"]
    assert {items["rd"], items["fe"]} <= visible
    assert items["root"] not in visible
    assert items["mkt"] not in visible


def test_ac_rbac_07_dept_exact(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07③：DEPT 角色列表精确匹配本部门 Items。"""
    role_id = _mk_role(client, superuser_token_headers, "DEPT")
    email, password, user_id = scope_fixture["users"]["fe"]
    _assign(client, superuser_token_headers, user_id, [role_id])
    assert _list_ids(client, _login(client, email, password)) == {
        scope_fixture["items"]["fe"]
    }


def test_ac_rbac_07_self_exact(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07④：SELF 角色列表精确匹配自己的 Items。"""
    role_id = _mk_role(client, superuser_token_headers, "SELF")
    email, password, user_id = scope_fixture["users"]["root"]
    _assign(client, superuser_token_headers, user_id, [role_id])
    assert _list_ids(client, _login(client, email, password)) == {
        scope_fixture["items"]["root"]
    }


def test_ac_rbac_07_custom_department(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07⑤：CUSTOM（{市场部}）角色只看到市场部 Items。"""
    role_id = _mk_role(
        client,
        superuser_token_headers,
        "CUSTOM",
        department_ids=[scope_fixture["depts"]["mkt"]],
    )
    email, password, user_id = scope_fixture["users"]["rd"]
    _assign(client, superuser_token_headers, user_id, [role_id])
    visible = _list_ids(client, _login(client, email, password))
    items = scope_fixture["items"]
    assert items["mkt"] in visible
    assert {items["rd"], items["fe"], items["root"]}.isdisjoint(visible)


def test_ac_rbac_07_multi_role_union(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07⑥：多角色范围并集（DEPT + SELF）。"""
    dept_role = _mk_role(client, superuser_token_headers, "DEPT")
    self_role = _mk_role(client, superuser_token_headers, "SELF")
    email, password, user_id = scope_fixture["users"]["rd"]
    _assign(client, superuser_token_headers, user_id, [dept_role, self_role])
    visible = _list_ids(client, _login(client, email, password))
    items = scope_fixture["items"]
    # DEPT(本部门 rd) ∪ SELF(本人) = {item-rd}（fe 在子部门、root 在父部门，均不可见）
    assert {items["rd"]} <= visible
    assert {items["fe"], items["root"], items["mkt"]}.isdisjoint(visible)


def test_ac_rbac_07_no_roles_empty(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07⑦：无角色用户列表为空。"""
    email, password, user_id = scope_fixture["users"]["mkt"]
    _assign(client, superuser_token_headers, user_id, [])
    assert _list_ids(client, _login(client, email, password)) == set()


def test_ac_rbac_07_cross_department_forbidden(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07⑧：详情越权 403、更新越权 403、删除越权 403/404（AC 允许二义）。"""
    self_role = _mk_role(client, superuser_token_headers, "SELF")
    email, password, user_id = scope_fixture["users"]["fe"]
    _assign(client, superuser_token_headers, user_id, [self_role])
    headers = _login(client, email, password)
    rd_item = scope_fixture["items"]["rd"]

    assert client.get(f"{API}/items/{rd_item}", headers=headers).status_code == 403
    updated = client.put(
        f"{API}/items/{rd_item}", headers=headers, json={"title": "hack"}
    )
    assert updated.status_code == 403
    assert client.delete(f"{API}/items/{rd_item}", headers=headers).status_code in (
        403,
        404,
    )


def test_ac_rbac_07_superuser_full(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07⑨：superuser 全量可见。"""
    assert set(scope_fixture["items"].values()) <= _list_ids(
        client, superuser_token_headers
    )


def test_ac_rbac_07_admin_builtin_subtree(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    scope_fixture: dict[str, Any],
) -> None:
    """AC-RBAC-07⑩：admin（内置 DEPT_AND_BELOW）挂研发部用户：见本部门子树，不见市场部。"""
    email, password, user_id = scope_fixture["users"]["rd"]
    api_assign_roles(client, superuser_token_headers, uuid.UUID(user_id), ["admin"])
    visible = _list_ids(client, _login(client, email, password))
    items = scope_fixture["items"]
    assert {items["rd"], items["fe"]} <= visible
    assert items["mkt"] not in visible
