"""后端功能测试：Items 的 SELF 数据范围（行级访问控制）。"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from tests.conftest import API_V1


def _create_item(client: Any, headers: dict[str, str], title: str) -> dict[str, Any]:
    response = client.post(
        f"{API_V1}/items/", headers=headers, json={"title": title}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_self_scope_isolation_between_users(
    app_client: Any,
    superuser_headers: dict[str, str],
    create_account: Callable[..., dict[str, Any]],
    login: Callable[[str, str], dict[str, str]],
) -> None:
    """默认 user 角色（SELF）：用户只见/可改自己的条目，越权 403，超管可见全部。"""
    account_a = create_account()
    account_b = create_account()
    headers_a = login(account_a["email"], account_a["password"])
    headers_b = login(account_b["email"], account_b["password"])

    title_a = f"条目 A {uuid.uuid4().hex[:6]}"
    title_b = f"条目 B {uuid.uuid4().hex[:6]}"
    item_a = _create_item(app_client, headers_a, title_a)
    item_b = _create_item(app_client, headers_b, title_b)

    # A 的列表只包含自己的条目
    list_a = app_client.get(f"{API_V1}/items/", headers=headers_a)
    assert list_a.status_code == 200
    ids_a = {item["id"] for item in list_a.json()["data"]}
    assert item_a["id"] in ids_a
    assert item_b["id"] not in ids_a

    # A 读取/修改/删除 B 的条目 → 403
    read_b = app_client.get(f"{API_V1}/items/{item_b['id']}", headers=headers_a)
    assert read_b.status_code == 403
    assert read_b.json()["detail"] == "Not enough permissions"

    update_b = app_client.put(
        f"{API_V1}/items/{item_b['id']}", headers=headers_a, json={"title": "hacked"}
    )
    assert update_b.status_code == 403
    assert update_b.json()["detail"] == "Not enough permissions"

    delete_b = app_client.delete(f"{API_V1}/items/{item_b['id']}", headers=headers_a)
    assert delete_b.status_code == 403

    # 自己的条目可改可删
    update_a = app_client.put(
        f"{API_V1}/items/{item_a['id']}",
        headers=headers_a,
        json={"title": f"{title_a}（已更新）"},
    )
    assert update_a.status_code == 200
    assert update_a.json()["title"] == f"{title_a}（已更新）"
    delete_a = app_client.delete(f"{API_V1}/items/{item_a['id']}", headers=headers_a)
    assert delete_a.status_code == 200

    # superuser 看到所有条目
    list_super = app_client.get(f"{API_V1}/items/", headers=superuser_headers)
    assert list_super.status_code == 200
    assert item_b["id"] in {item["id"] for item in list_super.json()["data"]}


def test_missing_item_returns_404_contract(app_client: Any, superuser_headers: dict[str, str]) -> None:
    """§8.1：不存在的条目 → 404 `Item not found`。"""
    missing = uuid.uuid4()
    response = app_client.get(f"{API_V1}/items/{missing}", headers=superuser_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Item not found"
