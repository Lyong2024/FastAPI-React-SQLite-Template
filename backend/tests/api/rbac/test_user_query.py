"""AC-RBAC-13：用户搜索与部门筛选（§12 / §6.1）。

GET /users/?q= 按邮箱子串过滤；?department_id= 按部门过滤；
不传参数时与模板行为一致（含分页计数 count）。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

API = "/api/v1"


def test_ac_rbac_13_q_filter(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-13①：q 邮箱子串过滤精确命中。"""
    suffix = uuid.uuid4().hex[:8]
    email_a = f"qa-{suffix}@example.com"
    email_b = f"qb-{suffix}@example.com"
    for email in (email_a, email_b):
        created = client.post(
            f"{API}/users/",
            headers=superuser_token_headers,
            json={"email": email, "password": "x" * 16},
        )
        assert created.status_code == 200

    response = client.get(
        f"{API}/users/", params={"q": suffix}, headers=superuser_token_headers
    )
    assert response.status_code == 200
    emails = {u["email"] for u in response.json()["data"]}
    assert {email_a, email_b} <= emails
    assert all(suffix in e for e in emails)


def test_ac_rbac_13_department_filter(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-13②：department_id 过滤只返回该部门用户。"""
    dept = client.post(
        f"{API}/departments/",
        headers=superuser_token_headers,
        json={"name": "筛选部", "code": f"f-{uuid.uuid4().hex[:8]}"},
    )
    assert dept.status_code == 201
    dept_id = dept.json()["id"]

    email = f"dep-{uuid.uuid4().hex}@example.com"
    created = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": "x" * 16},
    )
    assert created.status_code == 200
    user_id = created.json()["id"]
    patched = client.patch(
        f"{API}/users/{user_id}",
        headers=superuser_token_headers,
        json={"department_id": dept_id},
    )
    assert patched.status_code == 200

    response = client.get(
        f"{API}/users/",
        params={"department_id": dept_id},
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert [u["email"] for u in response.json()["data"]] == [email]


def test_ac_rbac_13_no_params_template_behavior(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """AC-RBAC-13③：不传参数与模板行为一致（data + count）。"""
    response = client.get(f"{API}/users/", headers=superuser_token_headers)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["data"], list)
    assert body["count"] == len(body["data"])
