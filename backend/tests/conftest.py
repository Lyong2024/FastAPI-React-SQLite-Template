"""测试夹具（RBAC 新架构，规划文档 §3.5 / §11.1）。

设计要点：
- session 级临时 sqlite 文件库（`tmp_path_factory`），经 `alembic upgrade head`
  建表、`app.initial_data` 种子（子进程 + 环境变量注入，绕开全局 `settings`）；
- `build_runtime(test_settings)` 构建会话级 `PersistenceRuntime`，`db` fixture
  由其 `session_factory` 提供会话（保持旧测试 `db: Session` 的查询/清理语义）；
- `client` fixture 通过替换 `app.main.settings` 让 lifespan 用测试配置构建
  runtime，并断言 `app.state.runtime` 指向测试库；
- 旧 fixture 名（`client` / `superuser_token_headers` / `normal_user_token_headers`
  / `db`）全部保留，模板既有测试文件无需改名。
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from app.core.config import settings as global_settings
from app.persistence.runtime import PersistenceRuntime, build_runtime
from app.repositories.ports import UnitOfWork

if TYPE_CHECKING:
    from app.core.config import Settings

BACKEND_DIR = Path(__file__).resolve().parents[1]

logger = logging.getLogger(__name__)

API_V1 = global_settings.API_V1_STR

# §4.3 系统权限目录（27 条，测试侧镜像，断言基准）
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

# §4.3 菜单叶路径（/rbac/me 的 menus 断言基准）
MENU_LEAF_PATHS: tuple[str, ...] = (
    "/rbac/roles",
    "/rbac/permissions",
    "/rbac/departments",
    "/rbac/user-roles",
)


@pytest.fixture(scope="session")
def test_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """测试专用 Settings：临时 sqlite 文件库 + 测试凭据（kwargs 覆盖）。"""
    from app.core.config import Settings

    db_path = tmp_path_factory.mktemp("test-db") / "test.db"
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
        SECRET_KEY="test-secret-key-not-changethis",
        FIRST_SUPERUSER="admin@example.com",
        FIRST_SUPERUSER_PASSWORD="test-password-not-changethis",
        PROJECT_NAME="test",
    )


@pytest.fixture(scope="session", autouse=True)
def _align_global_settings(test_settings: Settings) -> Generator[None]:
    """把全局 `app.core.config.settings` 的关键字段对齐到测试值。

    原因：`app/services`/`app/api/deps`/旧测试文件均持全局单例的引用，
    而 `client` 只替换了 `app.main.settings`。不对齐会导致：旧测试用全局
    `FIRST_SUPERUSER_PASSWORD`（.env 的 changethis）登录种子库失败、
    手工签发 JWT 与 deps 校验使用的 SECRET_KEY 不一致。会话结束恢复原值。
    """
    fields = ("SECRET_KEY", "FIRST_SUPERUSER", "FIRST_SUPERUSER_PASSWORD")
    saved = {field: getattr(global_settings, field) for field in fields}
    for field in fields:
        setattr(global_settings, field, getattr(test_settings, field))
    yield
    for field, value in saved.items():
        setattr(global_settings, field, value)


def _prepare_database(settings: Settings) -> None:
    """子进程执行迁移与种子：环境变量注入测试库与测试凭据。"""
    env = {
        **os.environ,
        "DATABASE_URL": settings.DATABASE_URL,
        "FIRST_SUPERUSER": str(settings.FIRST_SUPERUSER),
        "FIRST_SUPERUSER_PASSWORD": settings.FIRST_SUPERUSER_PASSWORD,
    }
    commands = (
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        [sys.executable, "-m", "app.initial_data"],
    )
    for command in commands:
        result = subprocess.run(
            command,
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            logger.error("命令失败 %s: %s", command, result.stderr)
            raise RuntimeError(f"{' '.join(command)} 失败：{result.stderr}")


def _cleanup_tables(session: Session) -> None:
    """按外键依赖顺序清空业务表（sqlite 文件库，session 级清理）。"""
    from app.persistence.sql.tables import (
        DepartmentRow,
        ItemRow,
        PermissionRow,
        RoleDepartmentRow,
        RolePermissionRow,
        RoleRow,
        UserRoleRow,
        UserRow,
    )

    # 清理属测试维护操作：临时关外键，规避 permission 自引用/依赖序问题
    session.execute(text("PRAGMA foreign_keys=OFF"))
    for model in (
        ItemRow,
        UserRoleRow,
        RolePermissionRow,
        RoleDepartmentRow,
        RoleRow,
        PermissionRow,
        DepartmentRow,
        UserRow,
    ):
        session.execute(delete(model))
    session.execute(text("PRAGMA foreign_keys=ON"))
    session.commit()


@pytest.fixture(scope="session")
def runtime(test_settings: Settings) -> Generator[PersistenceRuntime]:
    """会话级持久化运行时：迁移 → 种子 → build_runtime → dispose。"""
    _prepare_database(test_settings)
    rt = build_runtime(test_settings)
    yield rt
    rt.dispose()


@pytest.fixture(scope="session", autouse=True)
def db(runtime: PersistenceRuntime) -> Generator[Session]:
    """保留旧语义：返回可直接查询/清理的 Session；会话结束清空数据表。"""
    with runtime.session_factory() as session:
        yield session
        _cleanup_tables(session)


@pytest.fixture()
def uow(runtime: PersistenceRuntime) -> Generator[UnitOfWork]:
    """function 级工作单元：旧测试 `db` 上的 crud 写操作改经服务层 + uow。"""
    with runtime.create_uow() as u:
        yield u


def _login(
    client: TestClient, api_v1_str: str, email: str, password: str
) -> dict[str, str]:
    response = client.post(
        f"{api_v1_str}/login/access-token",
        data={"username": email, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def client(
    test_settings: Settings, runtime: PersistenceRuntime
) -> Generator[TestClient]:
    """TestClient：lifespan 经替换后的 settings 构建测试 runtime。"""
    import app.main as app_main

    original_settings = app_main.settings  # type: ignore[attr-defined]
    app_main.settings = test_settings  # type: ignore[attr-defined]
    with TestClient(app_main.app) as c:
        health = runtime.health()
        assert health.database.healthy
        engine: Engine = app_main.app.state.runtime.engine
        assert (
            make_url(str(engine.url)).database
            == make_url(test_settings.DATABASE_URL).database
        )
        yield c
    app_main.settings = original_settings  # type: ignore[attr-defined]


@pytest.fixture()
def superuser_token_headers(
    client: TestClient, runtime: PersistenceRuntime, test_settings: Settings
) -> dict[str, str]:
    """超管 token（function 级）。

    新令牌撤销设计下，先前用例改密/重置会使库中密码偏离测试值或 token_version
    递增；登录失败时经 uow 把超管密码重置为测试密码后重试（自愈，不改任何断言）。
    """
    from app.core.security import get_password_hash

    email = str(test_settings.FIRST_SUPERUSER)
    password = test_settings.FIRST_SUPERUSER_PASSWORD
    response = client.post(
        f"{test_settings.API_V1_STR}/login/access-token",
        data={"username": email, "password": password},
    )
    if response.status_code != 200:
        with runtime.create_uow() as reset_uow:
            user = reset_uow.users.get_by_email(email)
            if user is not None:
                from dataclasses import replace

                reset_uow.users.save(
                    replace(user, hashed_password=get_password_hash(password))
                )
                reset_uow.commit()
        response = client.post(
            f"{test_settings.API_V1_STR}/login/access-token",
            data={"username": email, "password": password},
        )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def _normal_user_password() -> str:
    """会话内稳定的普通用户密码（function 级 token fixture 需重复登录）。"""
    return uuid.uuid4().hex


@pytest.fixture()
def normal_user_token_headers(
    client: TestClient,
    runtime: PersistenceRuntime,
    test_settings: Settings,
    _normal_user_password: str,
) -> dict[str, str]:
    """普通用户（EMAIL_TEST_USER）：不存在则经服务层创建（自动绑定默认 user 角色），再登录取 token。"""
    from app.schemas.user import UserCreate
    from app.services.user_service import create_user as create_user_svc

    email = str(test_settings.EMAIL_TEST_USER)
    password = _normal_user_password
    with runtime.create_uow() as uow:
        if uow.users.get_by_email(email) is None:
            create_user_svc(uow, UserCreate(email=email, password=password))
    return _login(client, test_settings.API_V1_STR, email, password)


# ---------------------------------------------------------------------------
# RBAC 测试辅助（依赖 B5 端点；骨架用例与 Wave 3 共用）
# ---------------------------------------------------------------------------


def api_create_user(
    client: TestClient, headers: dict[str, str], email: str, password: str
) -> uuid.UUID:
    """经 `POST /users/` 建用户，返回 user id。"""
    response = client.post(
        f"{API_V1}/users/",
        headers=headers,
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return uuid.UUID(str(response.json()["id"]))


def api_role_id(client: TestClient, headers: dict[str, str], code: str) -> uuid.UUID:
    """按 code 查角色 id（`GET /roles/?q=`），不存在则断言失败。"""
    response = client.get(f"{API_V1}/roles/", params={"q": code}, headers=headers)
    assert response.status_code == 200, response.text
    match = next(
        (r for r in response.json()["data"] if r["code"] == code),
        None,
    )
    assert match is not None, f"角色 {code} 不存在"
    return uuid.UUID(str(match["id"]))


def api_assign_roles(
    client: TestClient,
    headers: dict[str, str],
    user_id: uuid.UUID,
    role_codes: list[str],
) -> None:
    """`PUT /users/{id}/roles` 全量替换角色（按 code 解析 id）。"""
    role_ids = [str(api_role_id(client, headers, code)) for code in role_codes]
    response = client.put(
        f"{API_V1}/users/{user_id}/roles",
        headers=headers,
        json={"role_ids": role_ids},
    )
    assert response.status_code == 200, response.text


def api_create_department(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    code: str,
    parent_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """`POST /departments/` 建部门，返回 id。"""
    response = client.post(
        f"{API_V1}/departments/",
        headers=headers,
        json={
            "name": name,
            "code": code,
            "parent_id": str(parent_id) if parent_id else None,
        },
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(str(response.json()["id"]))


def api_permission_id(
    client: TestClient, headers: dict[str, str], code: str
) -> uuid.UUID:
    """按 code 查系统权限 id（`GET /permissions/` 扁平列表）。"""
    response = client.get(f"{API_V1}/permissions/", headers=headers)
    assert response.status_code == 200, response.text
    match = next((p for p in response.json()["data"] if p["code"] == code), None)
    assert match is not None, f"权限 {code} 不存在"
    return uuid.UUID(str(match["id"]))


def api_create_role(
    client: TestClient,
    headers: dict[str, str],
    code: str,
    name: str,
    permission_ids: list[str] | None = None,
    data_scope: str = "SELF",
    parent_id: str | None = None,
) -> uuid.UUID:
    """`POST /roles/` 建角色，返回 id。"""
    response = client.post(
        f"{API_V1}/roles/",
        headers=headers,
        json={
            "code": code,
            "name": name,
            "data_scope": data_scope,
            "parent_id": parent_id,
            "permission_ids": permission_ids or [],
        },
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(str(response.json()["id"]))


@pytest.fixture(scope="function")
def admin_token_headers(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    test_settings: Settings,
) -> dict[str, str]:
    """`admin` 角色用户（非 superuser）：API 建用户 + 绑定 admin + 登录。"""
    email = f"admin-{uuid.uuid4().hex}@example.com"
    password = uuid.uuid4().hex
    user_id = api_create_user(client, superuser_token_headers, email, password)
    api_assign_roles(client, superuser_token_headers, user_id, ["admin"])
    return _login(client, test_settings.API_V1_STR, email, password)
