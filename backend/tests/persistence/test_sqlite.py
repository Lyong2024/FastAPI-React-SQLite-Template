"""SQLite Provider：池参数、PRAGMA、内存库共享与目录自建（§3.4）。"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import QueuePool, StaticPool

from app.persistence.base import PoolSettings
from app.persistence.sql.sqlite import SQLiteProvider

_PRAGMA_EXTRA: dict[str, Any] = {
    "journal_mode": "WAL",
    "busy_timeout_ms": 5000,
    "synchronous": "NORMAL",
    "foreign_keys": True,
}


def _build(
    url: str, *, pool_size: int = 5, max_overflow: int = 10
) -> tuple[SQLiteProvider, Engine]:
    provider = SQLiteProvider()
    engine = provider.create_engine(
        url,
        pool=PoolSettings(pool_size=pool_size, max_overflow=max_overflow),
        echo=False,
        extra=_PRAGMA_EXTRA,
    )
    provider.configure_engine_events(engine)
    return provider, engine


def test_file_db_pragmas_and_pool(tmp_path: Path) -> None:
    db_file = tmp_path / "sub" / "app.db"
    provider, engine = _build(f"sqlite:///{db_file}", pool_size=7, max_overflow=3)
    try:
        assert db_file.parent.is_dir()
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.size() == 7
        assert engine.pool._max_overflow == 3
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"
            assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
            assert connection.execute(text("PRAGMA busy_timeout")).scalar() == 5000
            assert connection.execute(text("PRAGMA synchronous")).scalar() == 1
    finally:
        provider.dispose(engine)


def test_file_db_pragma_params_overridable(tmp_path: Path) -> None:
    """extra（Settings 派生）覆盖 Provider 默认 PRAGMA 参数。"""
    db_file = tmp_path / "app.db"
    provider = SQLiteProvider()
    engine = provider.create_engine(
        f"sqlite:///{db_file}",
        pool=PoolSettings(),
        echo=False,
        extra={
            "journal_mode": "DELETE",
            "busy_timeout_ms": 1234,
            "synchronous": "FULL",
            "foreign_keys": False,
        },
    )
    provider.configure_engine_events(engine)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA journal_mode")).scalar() == "delete"
            assert connection.execute(text("PRAGMA busy_timeout")).scalar() == 1234
            assert connection.execute(text("PRAGMA synchronous")).scalar() == 2
            assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 0
    finally:
        provider.dispose(engine)


def test_memory_db_static_pool_cross_thread() -> None:
    """`sqlite://` 内存库：StaticPool + check_same_thread=False，跨线程共享数据。"""
    provider, engine = _build("sqlite://")
    try:
        assert isinstance(engine.pool, StaticPool)
        with engine.connect() as connection:
            connection.execute(text("CREATE TABLE t (v INTEGER)"))
            connection.execute(text("INSERT INTO t (v) VALUES (42)"))
            connection.commit()

        results: list[int] = []

        def _read() -> None:
            with engine.connect() as connection:
                value = connection.execute(text("SELECT v FROM t")).scalar()
                assert value is not None
                results.append(value)

        thread = threading.Thread(target=_read)
        thread.start()
        thread.join(timeout=10)
        assert results == [42]
    finally:
        provider.dispose(engine)


def test_memory_url_detection() -> None:
    from app.persistence.sql.sqlite import _is_memory_url

    assert _is_memory_url("sqlite://")
    assert _is_memory_url("sqlite:///:memory:")
    assert not _is_memory_url("sqlite:///./data/app.db")
