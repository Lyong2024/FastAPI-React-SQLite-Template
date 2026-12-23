"""URL 规范化与驱动缺失检测（§3.3 别名表 / §3.4 驱动策略）。"""

from __future__ import annotations

import importlib.util

import pytest

from app.persistence.base import PersistenceConfigurationError, PoolSettings
from app.persistence.sql.mysql import MySQLProvider
from app.persistence.sql.postgresql import PostgreSQLProvider
from app.persistence.sql.provider import require_driver
from app.persistence.sql.sqlite import SQLiteProvider


def test_postgres_normalize() -> None:
    provider = PostgreSQLProvider()
    expected = "postgresql+psycopg://u:p@h:5432/db"
    assert provider.normalize_url("postgres://u:p@h:5432/db") == expected
    assert provider.normalize_url("postgresql://u:p@h:5432/db") == expected
    assert provider.normalize_url(expected) == expected


def test_mysql_normalize() -> None:
    provider = MySQLProvider()
    expected = "mysql+pymysql://u:p@h:3306/db"
    assert provider.normalize_url("mysql://u:p@h:3306/db") == expected
    assert provider.normalize_url("mariadb://u:p@h:3306/db") == expected
    assert provider.normalize_url(expected) == expected


def test_sqlite_normalize() -> None:
    provider = SQLiteProvider()
    expected = "sqlite+pysqlite:///./data/app.db"
    assert provider.normalize_url("sqlite:///./data/app.db") == expected
    assert provider.normalize_url(expected) == expected


@pytest.mark.skipif(
    importlib.util.find_spec("psycopg") is not None,
    reason="psycopg 已安装；驱动缺失分支不适用",
)
def test_postgres_missing_driver_error() -> None:
    """psycopg 未安装时 create_engine 抛启动期明确错误（而非运行期 ImportError）。"""
    with pytest.raises(PersistenceConfigurationError, match="uv sync --extra postgres"):
        PostgreSQLProvider().create_engine(
            "postgresql://u@h/db", pool=PoolSettings(), echo=False, extra={}
        )


def test_require_driver() -> None:
    require_driver("sqlalchemy", "unused")
    with pytest.raises(PersistenceConfigurationError, match="hint-text"):
        require_driver("definitely_missing_module_xyz", "hint-text")
