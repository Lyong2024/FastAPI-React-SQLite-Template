"""项目级功能测试夹具（``tests/`` 根）。

本目录是**功能测试**套件，按特性组织（``tests/backend`` / ``tests/frontend`` /
``tests/deploy``），与 ``backend/tests``（实现级单元/集成测试）互补：

- ``tests/backend``  —— 以真实 FastAPI 应用（TestClient）验证用户旅程与验收契约；
- ``tests/frontend`` —— 验证构建产物、SPA 深链托管与生成客户端契约；
- ``tests/deploy``   —— 验证部署配置（Compose / Dockerfile / 环境变量 / 脚本）。

运行方式（仓库根目录）::

    python tests/run.py                 # 全部特性
    python tests/run.py backend         # 仅后端功能
    python tests/run.py frontend deploy # 指定多个特性
    uv run --project backend pytest tests/backend -q   # 直接调用 pytest

导入本模块时即固定测试环境变量（指向临时 SQLite 库），**不会触碰**开发库
``backend/database/app.db``。
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
DEPLOY_DIR = BACKEND_DIR / "deploy"
DOCS_DIR = REPO_ROOT / "docs"
TESTS_DIR = REPO_ROOT / "tests"

API_V1 = "/api/v1"

SUPERUSER_EMAIL = "admin@example.com"
SUPERUSER_PASSWORD = "functional-tests-password-123"

# 系统权限目录（§4.3，27 条：1 目录 + 4 菜单 + 22 按钮码）
SYSTEM_PERMISSION_CODES: tuple[str, ...] = (
    "dir:system",
    "menu:role",
    "role:read",
    "role:create",
    "role:update",
    "role:delete",
    "role:assign-permission",
    "menu:permission",
    "permission:read",
    "permission:create",
    "permission:update",
    "permission:delete",
    "menu:department",
    "department:read",
    "department:create",
    "department:update",
    "department:delete",
    "menu:user-grant",
    "user:read",
    "user:create",
    "user:update",
    "user:delete",
    "user:assign-role",
    "item:read",
    "item:create",
    "item:update",
    "item:delete",
)

MENU_LEAF_PATHS: tuple[str, ...] = (
    "/rbac/roles",
    "/rbac/permissions",
    "/rbac/departments",
    "/rbac/user-roles",
)

# ---------------------------------------------------------------------------
# 在导入 app.core.config 之前固定测试环境变量。
# 真实环境变量优先级高于 backend/.env，因此会覆盖开发配置。
# ---------------------------------------------------------------------------
_TMP_DIR = Path(tempfile.mkdtemp(prefix="rbac-functional-tests-"))
TEST_DATABASE_URL = f"sqlite:///{(_TMP_DIR / 'functional.db').as_posix()}"

_ENV_OVERRIDES = {
    "DATABASE_URL": TEST_DATABASE_URL,
    "SECRET_KEY": "functional-tests-secret-key-0123456789abcdef",
    "FIRST_SUPERUSER": SUPERUSER_EMAIL,
    "FIRST_SUPERUSER_PASSWORD": SUPERUSER_PASSWORD,
    "PROJECT_NAME": "FastAPI-Template Functional Tests",
    "FASTAPI_ENV": "development",
    "REDIS_URL": "",
}
os.environ.update(_ENV_OVERRIDES)

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ---------------------------------------------------------------------------
# 路径 fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def backend_dir() -> Path:
    return BACKEND_DIR


@pytest.fixture(scope="session")
def frontend_dir() -> Path:
    return FRONTEND_DIR


@pytest.fixture(scope="session")
def deploy_dir() -> Path:
    return DEPLOY_DIR


@pytest.fixture(scope="session")
def tests_dir() -> Path:
    return TESTS_DIR


@pytest.fixture(scope="session")
def docs_dir() -> Path:
    return DOCS_DIR


@pytest.fixture(scope="session")
def api() -> str:
    """API 前缀（/api/v1）。"""
    return API_V1


# ---------------------------------------------------------------------------
# 数据库与客户端
# ---------------------------------------------------------------------------
def _run_backend_command(args: list[str]) -> None:
    result = subprocess.run(
        [sys.executable, *args],
        cwd=str(BACKEND_DIR),
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"backend 命令失败: {' '.join(args)}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


@pytest.fixture(scope="session", autouse=True)
def database_ready() -> Generator[None]:
    """会话开始时：在临时 SQLite 库上执行迁移 + 幂等种子。"""
    _run_backend_command(["-m", "alembic", "upgrade", "head"])
    _run_backend_command(["-m", "app.initial_data"])
    yield


@pytest.fixture(scope="session")
def app_client(database_ready: None) -> Generator[Any]:
    """真实 FastAPI 应用的 TestClient（lifespan 构建测试 runtime）。"""
    from app.core.config import settings

    # 功能测试不依赖 SMTP：关闭邮件发送分支（模板路由在 emails_enabled 时会发信）
    settings.SMTP_HOST = None

    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        yield client


# ---------------------------------------------------------------------------
# 认证与数据构造辅助
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def login(app_client: Any) -> Callable[[str, str], dict[str, str]]:
    def _login(email: str, password: str) -> dict[str, str]:
        response = app_client.post(
            f"{API_V1}/login/access-token",
            data={"username": email, "password": password},
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _login


@pytest.fixture(scope="session")
def superuser_headers(login: Callable[[str, str], dict[str, str]]) -> dict[str, str]:
    return login(SUPERUSER_EMAIL, SUPERUSER_PASSWORD)


def _role_id(client: Any, headers: dict[str, str], code: str) -> str:
    response = client.get(f"{API_V1}/roles/", params={"q": code}, headers=headers)
    assert response.status_code == 200, response.text
    match = next(
        (r for r in response.json()["data"] if r["code"] == code),
        None,
    )
    assert match is not None, f"role {code!r} not found"
    return str(match["id"])


def _permission_id(client: Any, headers: dict[str, str], code: str) -> str:
    response = client.get(f"{API_V1}/permissions/", headers=headers)
    assert response.status_code == 200, response.text
    match = next(
        (p for p in response.json()["data"] if p["code"] == code),
        None,
    )
    assert match is not None, f"permission {code!r} not found"
    return str(match["id"])


def _create_account(
    client: Any,
    admin_headers: dict[str, str],
    *,
    email: str | None = None,
    password: str | None = None,
    full_name: str | None = None,
) -> dict[str, Any]:
    """经 `POST /users/` 创建用户（自动绑定默认 user 角色）。"""
    email = email or f"user-{uuid.uuid4().hex[:10]}@example.com"
    password = password or "Functional-pass-123"
    payload: dict[str, Any] = {"email": email, "password": password}
    if full_name is not None:
        payload["full_name"] = full_name
    response = client.post(f"{API_V1}/users/", headers=admin_headers, json=payload)
    assert response.status_code == 200, response.text
    user = response.json()
    return {"id": str(user["id"]), "email": email, "password": password}


def _resolve_role_ref(client: Any, headers: dict[str, str], ref: str) -> str:
    """角色引用可以是角色 code（如 ``admin``）或角色 id（UUID 字符串）。"""
    try:
        uuid.UUID(str(ref))
    except ValueError:
        return _role_id(client, headers, str(ref))
    return str(ref)


def _assign_roles(
    client: Any,
    admin_headers: dict[str, str],
    user_id: str,
    role_refs: list[str],
) -> Any:
    """`PUT /users/{id}/roles` 全量替换（role_refs 为最终完整角色集合，可传 code 或 id）。"""
    role_ids = [_resolve_role_ref(client, admin_headers, ref) for ref in role_refs]
    response = client.put(
        f"{API_V1}/users/{user_id}/roles",
        headers=admin_headers,
        json={"role_ids": role_ids},
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="session")
def create_account(
    app_client: Any, superuser_headers: dict[str, str]
) -> Callable[..., dict[str, Any]]:
    """返回 `create_account(email=None, password=None, full_name=None)` 工厂。"""

    def _factory(
        *,
        email: str | None = None,
        password: str | None = None,
        full_name: str | None = None,
    ) -> dict[str, Any]:
        return _create_account(
            app_client,
            superuser_headers,
            email=email,
            password=password,
            full_name=full_name,
        )

    return _factory


@pytest.fixture(scope="session")
def assign_roles(
    app_client: Any, superuser_headers: dict[str, str]
) -> Callable[[str, list[str], dict[str, str] | None], Any]:
    """返回 `assign_roles(user_id, role_codes, headers=None)` 工厂。"""

    def _factory(
        user_id: str,
        role_codes: list[str],
        headers: dict[str, str] | None = None,
    ) -> Any:
        return _assign_roles(
            app_client,
            headers or superuser_headers,
            user_id,
            role_codes,
        )

    return _factory


@pytest.fixture(scope="session")
def role_id_of(
    app_client: Any, superuser_headers: dict[str, str]
) -> Callable[[str], str]:
    return lambda code: _role_id(app_client, superuser_headers, code)


@pytest.fixture(scope="session")
def permission_id_of(
    app_client: Any, superuser_headers: dict[str, str]
) -> Callable[[str], str]:
    return lambda code: _permission_id(app_client, superuser_headers, code)


@pytest.fixture(scope="session")
def make_role(
    app_client: Any, superuser_headers: dict[str, str]
) -> Callable[..., dict[str, Any]]:
    """创建角色：`make_role(code=None, name="...", permission_codes=(), data_scope="SELF", parent_id=None)`。"""

    def _factory(
        *,
        code: str | None = None,
        name: str = "Functional Role",
        permission_codes: list[str] | tuple[str, ...] = (),
        data_scope: str = "SELF",
        parent_id: str | None = None,
    ) -> dict[str, Any]:
        code = code or f"role-{uuid.uuid4().hex[:10]}"
        permission_ids = [
            _permission_id(app_client, superuser_headers, c)
            for c in permission_codes
        ]
        payload: dict[str, Any] = {
            "code": code,
            "name": name,
            "data_scope": data_scope,
            "permission_ids": permission_ids,
        }
        if parent_id is not None:
            payload["parent_id"] = parent_id
        response = app_client.post(
            f"{API_V1}/roles/", headers=superuser_headers, json=payload
        )
        assert response.status_code == 201, response.text
        detail = response.json()
        return {"id": str(detail["id"]), "code": code, "raw": detail}

    return _factory
