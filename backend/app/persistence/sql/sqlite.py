"""SQLite Provider（对应规划文档 §3.4 sqlite 行）。

- 文件库：自动创建父目录 + QueuePool 全参数；
- 内存库（`:memory:` / `mode=memory`）：StaticPool + check_same_thread=False，
  保证 TestClient 跨线程共享同一连接；
- connect 事件统一执行 PRAGMA（foreign_keys/busy_timeout/journal_mode/synchronous，
  内存库跳过 journal_mode）；
- 迁移启用 batch DDL（SQLite 的 ALTER 能力有限）。
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import QueuePool, StaticPool

from app.persistence.base import (
    PoolSettings,
    ProviderCapabilities,
)
from app.persistence.registry import ProviderRegistry
from app.persistence.sql.provider import SQLAlchemyProviderBase

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy.engine import Engine


def _is_memory_url(url: str) -> bool:
    """判断是否内存库：空路径 / `:memory:` / `memory` 或查询串 `mode=memory`。"""
    parsed = make_url(url)
    database = parsed.database or ""
    if database in ("", ":memory:", "memory"):
        return True
    return parsed.query.get("mode") == "memory"


@ProviderRegistry.register
class SQLiteProvider(SQLAlchemyProviderBase):
    """SQLite 持久化 Provider（标准库 sqlite3，无额外依赖）。"""

    name: ClassVar[str] = "sqlite"

    # PRAGMA 参数默认值；create_engine 时由 extra（Settings 派生）覆盖
    _pragma: dict[str, Any] = {
        "journal_mode": "WAL",
        "busy_timeout_ms": 5000,
        "synchronous": "NORMAL",
        "foreign_keys": True,
    }

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            dialect="sqlite",
            schemes=("sqlite", "sqlite+pysqlite"),
            requires_batch_ddl=True,
        )

    @classmethod
    def accepts(cls, url: str) -> bool:
        return make_url(url).drivername.startswith("sqlite")

    def normalize_url(self, url: str) -> str:
        parsed = make_url(url)
        if parsed.drivername == "sqlite":
            return parsed.set(drivername="sqlite+pysqlite").render_as_string(
                hide_password=False
            )
        return url

    def create_engine(
        self,
        url: str,
        *,
        pool: PoolSettings,
        echo: bool,
        extra: Mapping[str, Any],
    ) -> Engine:
        """按文件库/内存库分别装配池；PRAGMA 参数暂存供事件监听使用。"""
        from sqlalchemy import create_engine

        self._pragma = dict(extra) if extra else dict(SQLiteProvider._pragma)
        memory = _is_memory_url(url)
        if not memory:
            database = make_url(url).database
            if database:
                Path(database).parent.mkdir(parents=True, exist_ok=True)
            return create_engine(
                url,
                echo=echo,
                poolclass=QueuePool,
                pool_size=pool.pool_size,
                max_overflow=pool.max_overflow,
                pool_timeout=pool.pool_timeout,
                pool_recycle=pool.pool_recycle,
                pool_pre_ping=pool.pool_pre_ping,
                pool_use_lifo=pool.pool_use_lifo,
                connect_args={
                    "check_same_thread": False,
                    "timeout": pool.connect_timeout,
                },
            )
        return create_engine(
            url,
            echo=echo,
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )

    def configure_engine_events(self, engine: Engine) -> None:
        """挂 connect 事件执行 PRAGMA（§3.4 sqlite 行）。"""
        pragma = self._pragma
        memory = _is_memory_url(str(engine.url))

        @event.listens_for(engine, "connect")
        def _apply_pragmas(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute(
                    f"PRAGMA foreign_keys={'ON' if pragma['foreign_keys'] else 'OFF'}"
                )
                cursor.execute(f"PRAGMA busy_timeout={int(pragma['busy_timeout_ms'])}")
                if not memory:
                    cursor.execute(f"PRAGMA journal_mode={pragma['journal_mode']}")
                cursor.execute(f"PRAGMA synchronous={pragma['synchronous']}")
            finally:
                cursor.close()
