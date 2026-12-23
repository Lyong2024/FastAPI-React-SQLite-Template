"""Deploy feature tests: environment template & Settings defaults contract."""

from __future__ import annotations

from pathlib import Path


def _parse_env_example(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def test_env_example_lives_under_backend_and_uses_database_dir(
    repo_root: Path, backend_dir: Path
) -> None:
    """环境变量样例位于 backend/.env.example；默认 SQLite 指向 ./database/app.db。"""
    example = backend_dir / ".env.example"
    assert example.is_file(), "backend/.env.example is missing"
    assert not (repo_root / ".env.example").exists(), "root .env.example should be moved"
    assert not (repo_root / ".env").exists(), "root .env should be moved to backend/.env"

    values = _parse_env_example(example)
    assert values["DATABASE_URL"] == "sqlite:///./database/app.db"


def test_env_example_covers_required_settings(backend_dir: Path) -> None:
    """关键 Settings 字段都在 .env.example 中可见（开箱即可运行）。"""
    values = _parse_env_example(backend_dir / ".env.example")
    required = {
        "FASTAPI_ENV",
        "PROJECT_NAME",
        "API_V1_STR",
        "SECRET_KEY",
        "FIRST_SUPERUSER",
        "FIRST_SUPERUSER_PASSWORD",
        "DATABASE_URL",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "DB_POOL_TIMEOUT",
        "DB_POOL_RECYCLE",
        "DB_POOL_PRE_PING",
        "DB_POOL_USE_LIFO",
        "DB_CONNECT_TIMEOUT",
        "DB_ECHO",
        "SQLITE_JOURNAL_MODE",
        "SQLITE_BUSY_TIMEOUT_MS",
        "SQLITE_SYNCHRONOUS",
        "SQLITE_FOREIGN_KEYS",
        "REDIS_MAX_CONNECTIONS",
        "CACHE_ENABLED",
        "RBAC_CACHE_TTL_SECONDS",
        "TOKEN_DENYLIST_ENABLED",
        "LOGIN_RATE_LIMIT_ENABLED",
        "LOGIN_RATE_LIMIT_MAX",
        "LOGIN_RATE_LIMIT_WINDOW_SECONDS",
        "DEFAULT_USER_ROLE_CODE",
        "TRUSTED_PROXY_HEADERS",
        "SMTP_HOST",
        "SMTP_PORT",
        "EMAILS_FROM_EMAIL",
        "FRONTEND_HOST",
    }
    missing = required - set(values)
    assert not missing, f".env.example is missing keys: {sorted(missing)}"


def test_settings_default_database_url_points_to_database_dir() -> None:
    """Settings 字段默认值与 .env.example 一致：sqlite:///./database/app.db。"""
    from app.core.config import Settings

    default = Settings.model_fields["DATABASE_URL"].default
    assert default == "sqlite:///./database/app.db"


def test_gitignore_covers_runtime_artifacts(repo_root: Path) -> None:
    """根 .gitignore 忽略本地 .env、sqlite 数据文件与生成物。"""
    text = (repo_root / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in text
    assert "backend/database/*.db" in text
    assert "backend/app/frontend/" in text
    assert "frontend/dist/" in text
