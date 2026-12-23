"""T-6-05 多库矩阵骨架（AC-DB-02 / AC-DB-04）。

`TEST_POSTGRES_URL` / `TEST_MYSQL_URL` 存在才跑，否则 skipif（本机全 skip 为预期）。
每个真库执行：迁移 up→down→up、uow 核心读写冒烟、池参数断言。
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import cast

import pytest
from sqlalchemy.pool import QueuePool

from app.core.config import Settings
from app.core.security import get_password_hash
from app.domain.entities import UserEntity
from app.persistence.runtime import build_runtime

BACKEND_DIR = Path(__file__).resolve().parents[2]

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL", "")
MYSQL_URL = os.environ.get("TEST_MYSQL_URL", "")

_SECRET = "matrix-secret-key-0123456789abcdef"


def _alembic(url: str, *args: str) -> None:
    """子进程跑 alembic（环境变量覆盖全局 settings 的 DATABASE_URL）。"""
    env = {**os.environ, "DATABASE_URL": url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"alembic {' '.join(args)} 失败：{result.stderr}"


def _migration_cycle(url: str) -> None:
    _alembic(url, "upgrade", "head")
    _alembic(url, "downgrade", "base")
    _alembic(url, "upgrade", "head")


def _read_write_smoke(url: str) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        DATABASE_URL=url,
        SECRET_KEY=_SECRET,
        PROJECT_NAME="matrix",
    )
    runtime = build_runtime(settings)
    try:
        email = f"matrix-{uuid.uuid4().hex}@example.com"
        with runtime.create_uow() as uow:
            uow.users.add(
                UserEntity(
                    id=uuid.uuid4(),
                    email=email,
                    hashed_password=get_password_hash("pw" * 8),
                )
            )
            uow.commit()
        with runtime.create_uow() as uow:
            user = uow.users.get_by_email(email)
            assert user is not None
            assert user.email == email
    finally:
        runtime.dispose()


def _pool_params(url: str) -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        DATABASE_URL=url,
        DB_POOL_SIZE=7,
        DB_MAX_OVERFLOW=3,
        SECRET_KEY=_SECRET,
        PROJECT_NAME="matrix",
    )
    runtime = build_runtime(settings)
    try:
        pool = cast(QueuePool, runtime.engine.pool)
        assert pool.size() == 7
        assert pool._max_overflow == 3
    finally:
        runtime.dispose()


@pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL 未设置")
def test_postgres_matrix() -> None:
    """AC-DB-02/04：PostgreSQL 真库迁移环 + 读写冒烟 + 池参数。"""
    _migration_cycle(POSTGRES_URL)
    _read_write_smoke(POSTGRES_URL)
    _pool_params(POSTGRES_URL)


@pytest.mark.skipif(not MYSQL_URL, reason="TEST_MYSQL_URL 未设置")
def test_mysql_matrix() -> None:
    """AC-DB-02/04：MySQL 真库迁移环 + 读写冒烟 + 池参数。"""
    _migration_cycle(MYSQL_URL)
    _read_write_smoke(MYSQL_URL)
    _pool_params(MYSQL_URL)
