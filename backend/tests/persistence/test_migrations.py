"""Alembic 迁移 up→down→up 与 8 表结构断言（§3.5 / §4.2）。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from sqlite3 import connect

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

_BACKEND = Path(__file__).resolve().parents[2]

_EXPECTED_TABLES = {
    "user",
    "role",
    "permission",
    "department",
    "user_role",
    "role_permission",
    "role_department",
    "item",
    "alembic_version",
}


def _alembic(args: list[str], db_url: str) -> None:
    env = {**os.environ, "DATABASE_URL": db_url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=_BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def _table_names(db_file: Path) -> set[str]:
    with connect(db_file) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    return {row[0] for row in rows}


def test_migration_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "mig.db"
    db_url = f"sqlite:///{db_file}"

    _alembic(["upgrade", "head"], db_url)
    assert _EXPECTED_TABLES <= _table_names(db_file)

    _alembic(["downgrade", "base"], db_url)
    assert not (_EXPECTED_TABLES - {"alembic_version"} & _table_names(db_file))

    _alembic(["upgrade", "head"], db_url)
    assert _EXPECTED_TABLES <= _table_names(db_file)


def test_baseline_tables_columns(tmp_path: Path) -> None:
    """内存库离线跑 upgrade 后，列结构满足 §4.2 关键字段。"""
    db_url = f"sqlite:///{tmp_path / 'cols.db'}"
    _alembic(["upgrade", "head"], db_url)

    engine = create_engine(db_url, poolclass=StaticPool)
    try:
        from sqlalchemy import inspect

        inspector = inspect(engine)
        user_columns = {column["name"] for column in inspector.get_columns("user")}
        assert {"id", "email", "hashed_password", "is_active", "department_id"} <= (
            user_columns
        )
        indexes = {index["name"] for index in inspector.get_indexes("user_role")}
        assert indexes, "user_role 应有外键索引"
    finally:
        engine.dispose()
