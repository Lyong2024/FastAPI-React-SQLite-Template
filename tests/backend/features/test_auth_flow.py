"""后端功能测试：认证与令牌生命周期（登录 / claims / 撤销 / 退出）。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import jwt

from tests.conftest import (
    API_V1,
    MENU_LEAF_PATHS,
    SUPERUSER_EMAIL,
    SUPERUSER_PASSWORD,
    SYSTEM_PERMISSION_CODES,
)


def _flatten_menus(menus: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flat: list[dict[str, Any]] = []
    for menu in menus:
        flat.append(menu)
        flat.extend(_flatten_menus(menu.get("children") or []))
    return flat


def test_login_token_contains_required_claims(
    app_client: Any, login: Callable[[str, str], dict[str, str]]
) -> None:
    """AC-AUTH-01：登录签发的 JWT 含 sub/exp/iat/jti/ver。"""
    headers = login(SUPERUSER_EMAIL, SUPERUSER_PASSWORD)
    token = headers["Authorization"].removeprefix("Bearer ")

    from app.core.config import settings

    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    assert set(payload) >= {"sub", "exp", "iat", "jti", "ver"}
    assert payload["ver"] == 0
    # sub 为用户 id（UUID），由 /users/me 交叉确认
    me = app_client.get(f"{API_V1}/users/me", headers=headers)
    assert me.status_code == 200
    assert payload["sub"] == me.json()["id"]
    assert me.json()["email"] == SUPERUSER_EMAIL


def test_login_wrong_password_contract(app_client: Any) -> None:
    """§8.1：账密错误 → 400 `Incorrect email or password`。"""
    response = app_client.post(
        f"{API_V1}/login/access-token",
        data={"username": SUPERUSER_EMAIL, "password": "definitely-wrong-password"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Incorrect email or password"


def test_missing_token_returns_403_contract(app_client: Any) -> None:
    """§8.1：缺失令牌 → 403 `Could not validate credentials`。"""
    response = app_client.get(f"{API_V1}/users/me")
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate credentials"


def test_superuser_rbac_me_full_access(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """AC-RBAC-02：superuser 的 /rbac/me 具备全量权限、全菜单与 ALL 数据范围。"""
    response = app_client.get(f"{API_V1}/rbac/me", headers=superuser_headers)
    assert response.status_code == 200
    body = response.json()

    assert body["user"]["is_superuser"] is True
    assert body["data_scope"]["allow_all"] is True
    assert set(SYSTEM_PERMISSION_CODES) <= set(body["permissions"])

    menu_paths = {m["path"] for m in _flatten_menus(body["menus"])}
    assert set(MENU_LEAF_PATHS) <= menu_paths


def test_logout_returns_success_message(
    app_client: Any, superuser_headers: dict[str, str]
) -> None:
    """POST /login/logout 在无 Redis 时也返回成功（客户端丢弃令牌即可）。"""
    response = app_client.post(f"{API_V1}/login/logout", headers=superuser_headers)
    assert response.status_code == 200
    assert response.json()["message"] == "Logged out successfully"


def test_password_change_revokes_old_token(
    app_client: Any,
    create_account: Callable[..., dict[str, Any]],
    login: Callable[[str, str], dict[str, str]],
) -> None:
    """修改密码后旧令牌立即失效（ver 递增），新密码可重新登录。"""
    account = create_account()
    old_headers = login(account["email"], account["password"])

    new_password = "Brand-new-password-456"
    changed = app_client.patch(
        f"{API_V1}/users/me/password",
        headers=old_headers,
        json={"current_password": account["password"], "new_password": new_password},
    )
    assert changed.status_code == 200, changed.text

    # 旧令牌被撤销
    rejected = app_client.get(f"{API_V1}/users/me", headers=old_headers)
    assert rejected.status_code == 403
    assert rejected.json()["detail"] == "Could not validate credentials"

    # 新密码可登录且可访问
    new_headers = login(account["email"], new_password)
    ok = app_client.get(f"{API_V1}/users/me", headers=new_headers)
    assert ok.status_code == 200
    assert ok.json()["email"] == account["email"]
