"""后端功能测试：模板兼容性契约（健康检查 / 错误文案 / OpenAPI operationId）。"""

from __future__ import annotations

import uuid
from typing import Any

from tests.conftest import API_V1, SUPERUSER_EMAIL


def test_health_endpoints(app_client: Any) -> None:
    """模板 health-check 保持返回 true；新增 /utils/health/ 反映运行时状态。"""
    legacy = app_client.get(f"{API_V1}/utils/health-check/")
    assert legacy.status_code == 200
    assert legacy.json() is True

    health = app_client.get(f"{API_V1}/utils/health/")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["database"]["provider"] == "sqlite"
    assert body["database"]["healthy"] is True
    assert "latency_ms" in body["database"]
    assert set(body["cache"]) >= {"enabled", "provider", "healthy"}


def test_test_token_returns_current_user(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    response = app_client.post(f"{API_V1}/login/test-token", headers=superuser_headers)
    assert response.status_code == 200
    assert response.json()["email"] == SUPERUSER_EMAIL


def test_duplicate_email_texts_preserve_template_punctuation(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """§8.1：signup 文案无句点，管理入口 POST /users/ 文案带句点（均 400）。"""
    signup = app_client.post(
        f"{API_V1}/users/signup",
        json={"email": SUPERUSER_EMAIL, "password": "Duplicate-pass-123"},
    )
    assert signup.status_code == 400
    assert (
        signup.json()["detail"]
        == "The user with this email already exists in the system"
    )

    admin = app_client.post(
        f"{API_V1}/users/",
        headers=superuser_headers,
        json={"email": SUPERUSER_EMAIL, "password": "Duplicate-pass-123"},
    )
    assert admin.status_code == 400
    assert (
        admin.json()["detail"]
        == "The user with this email already exists in the system."
    )


def test_password_recovery_uniform_response(app_client: Any) -> None:
    """§8.1：不存在的邮箱同样返回统一文案（不泄露注册状态）。"""
    email = f"nobody-{uuid.uuid4().hex[:8]}@example.com"
    response = app_client.post(f"{API_V1}/password-recovery/{email}")
    assert response.status_code == 200
    assert (
        response.json()["message"]
        == "If that email is registered, we sent a password recovery link"
    )


def test_openapi_keeps_template_operation_ids(app_client: Any) -> None:
    """§8.2：旧端点 operationId（tag-route.name）逐字保留（openapi-ts SDK 兼容）。"""
    response = app_client.get(f"{API_V1}/openapi.json")
    assert response.status_code == 200
    spec = response.json()

    operation_ids = {
        operation["operationId"]
        for path_item in spec["paths"].values()
        for operation in path_item.values()
        if isinstance(operation, dict) and "operationId" in operation
    }
    expected_legacy = {
        "login-login_access_token",
        "login-test_token",
        "login-recover_password",
        "login-reset_password",
        "users-read_users",
        "users-create_user",
        "users-update_user_me",
        "users-update_password_me",
        "users-read_user_me",
        "users-delete_user_me",
        "users-register_user",
        "users-read_user_by_id",
        "users-update_user",
        "users-delete_user",
        "items-read_items",
        "items-create_item",
        "items-read_item",
        "items-update_item",
        "items-delete_item",
    }
    assert expected_legacy <= operation_ids
    # 新增 RBAC 端点也已导出
    assert {
        "rbac-read_me",
        "roles-read_roles",
        "roles-create_role",
        "permissions-read_permission_tree",
        "departments-read_department_tree",
    } <= operation_ids
