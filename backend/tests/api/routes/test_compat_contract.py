"""§8.1 兼容性契约：旧端点错误文案逐条断言（AC-COMPAT-02）。

对应规划文档 §8.1 表逐行；用例 ID 与表格场景一一对应。
依赖 Wave 3 的最终 API（S4 实现），本批仅保证语法与收集正确。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings as global_settings
from app.domain.entities import UserEntity
from app.persistence.runtime import PersistenceRuntime

if TYPE_CHECKING:
    from app.core.config import Settings

API = global_settings.API_V1_STR


def _signed_token_headers(subject: str) -> dict[str, str]:
    """用全局 SECRET_KEY 签发合法 JWT（sub=subject，无 ver → 视为 0）。"""
    token = jwt.encode(
        {
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "sub": subject,
        },
        global_settings.SECRET_KEY,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _create_user_via_uow(
    runtime: PersistenceRuntime,
    *,
    email: str,
    password: str,
    is_active: bool = True,
) -> UserEntity:
    from app.core.security import get_password_hash

    user = UserEntity(
        id=uuid.uuid4(),
        email=email,
        hashed_password=get_password_hash(password),
        is_active=is_active,
    )
    with runtime.create_uow() as uow:
        uow.users.add(user)
        uow.commit()
    return user


def test_health_check(client: TestClient) -> None:
    """§8.1：health-check → 200 True。"""
    response = client.get(f"{API}/utils/health-check/")
    assert response.status_code == 200
    assert response.json() is True


def test_token_missing(client: TestClient) -> None:
    """§8.1：令牌缺失 → 403 "Could not validate credentials"。

    待核对：依赖需 HTTPBearer(auto_error=False) 并抛统一文案（S4 T-5-01）。
    """
    response = client.get(f"{API}/users/me")
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate credentials"


def test_token_invalid(client: TestClient) -> None:
    """§8.1：令牌无效 → 403 "Could not validate credentials"。"""
    headers = {"Authorization": "Bearer not-a-real-token"}
    response = client.get(f"{API}/users/me", headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate credentials"


def test_token_user_not_found(client: TestClient) -> None:
    """§8.1：令牌对应用户不存在（合法 JWT + 随机 sub）→ 404 "User not found"。"""
    headers = _signed_token_headers(str(uuid.uuid4()))
    response = client.get(f"{API}/users/me", headers=headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "User not found"


def test_token_inactive_user(client: TestClient, runtime: PersistenceRuntime) -> None:
    """§8.1：停用用户令牌 → 400 "Inactive user"。

    构造：uow 建 is_active=False 用户 + 签发 ver=0 合法 JWT（token_version 默认 0）。
    """
    email = f"inactive-{uuid.uuid4().hex}@example.com"
    user = _create_user_via_uow(
        runtime, email=email, password="x" * 16, is_active=False
    )
    headers = _signed_token_headers(str(user.id))
    response = client.get(f"{API}/users/me", headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Inactive user"


def test_login_incorrect_password(client: TestClient, test_settings: Settings) -> None:
    """§8.1：登录账密错误 → 400 "Incorrect email or password"。"""
    response = client.post(
        f"{API}/login/access-token",
        data={
            "username": str(test_settings.FIRST_SUPERUSER),
            "password": "wrong-password",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Incorrect email or password"


def test_enough_privileges(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    """§8.1：权限不足（普通用户访问 /users/）→ 403 "The user doesn't have enough privileges"。"""
    response = client.get(f"{API}/users/", headers=normal_user_token_headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "The user doesn't have enough privileges"


def test_create_user_duplicate_email(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """§8.1：POST /users/ 邮箱重复 → 400（含句号）。"""
    email = f"dup-{uuid.uuid4().hex}@example.com"
    password = "x" * 16
    first = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert first.status_code == 200
    second = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email, "password": password},
    )
    assert second.status_code == 400
    assert (
        second.json()["detail"]
        == "The user with this email already exists in the system."
    )


def test_signup_duplicate_email(client: TestClient) -> None:
    """§8.1：/users/signup 邮箱重复 → 400（无句号）。"""
    email = f"signup-dup-{uuid.uuid4().hex}@example.com"
    password = "x" * 16
    first = client.post(
        f"{API}/users/signup", json={"email": email, "password": password}
    )
    assert first.status_code == 200
    second = client.post(
        f"{API}/users/signup", json={"email": email, "password": password}
    )
    assert second.status_code == 400
    assert (
        second.json()["detail"]
        == "The user with this email already exists in the system"
    )


def test_update_user_email_conflict(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """§8.1：更新用户邮箱冲突 → 409 "User with this email already exists"。"""
    email_a = f"user-a-{uuid.uuid4().hex}@example.com"
    email_b = f"user-b-{uuid.uuid4().hex}@example.com"
    password = "x" * 16
    created_a = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email_a, "password": password},
    )
    assert created_a.status_code == 200
    user_a_id = created_a.json()["id"]
    created_b = client.post(
        f"{API}/users/",
        headers=superuser_token_headers,
        json={"email": email_b, "password": password},
    )
    assert created_b.status_code == 200
    response = client.patch(
        f"{API}/users/{user_a_id}",
        headers=superuser_token_headers,
        json={"email": email_b},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "User with this email already exists"


def test_update_password_wrong_current(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """§8.1：修改密码原密码错误 → 400 "Incorrect password"。"""
    response = client.patch(
        f"{API}/users/me/password",
        headers=superuser_token_headers,
        json={
            "current_password": "wrong-current",
            "new_password": "x" * 16,
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Incorrect password"


def test_update_password_same(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    test_settings: Settings,
) -> None:
    """§8.1：新旧密码相同 → 400 "New password cannot be the same as the current one"。"""
    response = client.patch(
        f"{API}/users/me/password",
        headers=superuser_token_headers,
        json={
            "current_password": test_settings.FIRST_SUPERUSER_PASSWORD,
            "new_password": test_settings.FIRST_SUPERUSER_PASSWORD,
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "New password cannot be the same as the current one"
    )


def test_delete_self(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """§8.1：自删保护 → 403 "Super users are not allowed to delete themselves"。"""
    response = client.delete(f"{API}/users/me", headers=superuser_token_headers)
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "Super users are not allowed to delete themselves"
    )


def test_item_not_enough_permissions(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    """§8.1：Items 越权 → 403 "Not enough permissions"。"""
    created = client.post(
        f"{API}/items/",
        headers=superuser_token_headers,
        json={"title": "secret", "description": "d"},
    )
    assert created.status_code == 200
    item_id = created.json()["id"]
    response = client.get(f"{API}/items/{item_id}", headers=normal_user_token_headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "Not enough permissions"


def test_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """§8.1：Item 不存在 → 404 "Item not found"。"""
    response = client.get(
        f"{API}/items/{uuid.uuid4()}", headers=superuser_token_headers
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Item not found"


def test_reset_password_invalid_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """§8.1：重置密码无效令牌 → 400 "Invalid token"。"""
    response = client.post(
        f"{API}/reset-password/",
        headers=superuser_token_headers,
        json={"new_password": "x" * 16, "token": "invalid"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid token"


def test_password_recovery(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    """§8.1：密码恢复统一响应 → 200 泛化文案（不泄露邮箱存在性）。"""
    response = client.post(
        f"{API}/password-recovery/{uuid.uuid4().hex}@example.com",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 200
    assert response.json() == {
        "message": "If that email is registered, we sent a password recovery link"
    }


def test_db_session_fixture_usable(db: Session) -> None:
    """夹具语义保障：db fixture 可执行 ORM 查询（SQLAlchemy Session.execute）。"""
    from app.persistence.sql.tables import UserRow

    rows = db.execute(select(UserRow)).scalars().all()
    assert isinstance(rows, list)
