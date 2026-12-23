"""由 `Settings` 派生的持久化配置（对应规划文档 §3.4 / §7）。

`Settings` 仅在类型检查期导入：本模块运行时不依赖 pydantic-settings，
`app.persistence` 可被仅安装 sqlalchemy + 驱动的脚本独立使用（AC-DB-09）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.persistence.base import PoolSettings

if TYPE_CHECKING:
    from collections.abc import Mapping

    from app.core.config import Settings


@dataclass(frozen=True, slots=True)
class DatabaseConfig:
    """数据库连接配置：池参数 + 回显 + Provider 提示/插件 + SQLite PRAGMA 参数。"""

    pool: PoolSettings
    echo: bool
    provider_hint: str | None
    plugin_modules: tuple[str, ...]
    journal_mode: str = "WAL"
    busy_timeout_ms: int = 5000
    synchronous: str = "NORMAL"
    foreign_keys: bool = True

    @classmethod
    def from_settings(cls, settings: Settings) -> DatabaseConfig:
        """从 `Settings` 派生（字段映射见规划文档 §7 表）。"""
        return cls(
            pool=PoolSettings(
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_timeout=settings.DB_POOL_TIMEOUT,
                pool_recycle=settings.DB_POOL_RECYCLE,
                pool_pre_ping=settings.DB_POOL_PRE_PING,
                pool_use_lifo=settings.DB_POOL_USE_LIFO,
                connect_timeout=settings.DB_CONNECT_TIMEOUT,
            ),
            echo=settings.DB_ECHO,
            provider_hint=settings.DB_PROVIDER or None,
            plugin_modules=tuple(
                part.strip()
                for part in settings.DB_PROVIDER_PLUGINS.split(",")
                if part.strip()
            ),
            journal_mode=settings.SQLITE_JOURNAL_MODE,
            busy_timeout_ms=settings.SQLITE_BUSY_TIMEOUT_MS,
            synchronous=settings.SQLITE_SYNCHRONOUS,
            foreign_keys=settings.SQLITE_FOREIGN_KEYS,
        )

    def extra_for(self, provider_name: str) -> Mapping[str, Any]:
        """按 Provider 名给出 `create_engine(extra=...)` 专用参数。

        目前仅 SQLiteProvider 消费（PRAGMA 参数）；其余 Provider 忽略。
        """
        if provider_name == "sqlite":
            return {
                "journal_mode": self.journal_mode,
                "busy_timeout_ms": self.busy_timeout_ms,
                "synchronous": self.synchronous,
                "foreign_keys": self.foreign_keys,
            }
        return {}


@dataclass(frozen=True, slots=True)
class KVPoolSettings:
    """Redis 连接池参数（对应 §3.4 Redis 行）。"""

    url: str
    max_connections: int = 20
    socket_timeout: float = 2.0
    socket_connect_timeout: float = 2.0
    health_check_interval: int = 30

    @classmethod
    def from_settings(cls, settings: Settings) -> KVPoolSettings:
        """从 `Settings` 派生 KV 连接池参数。"""
        return cls(
            url=settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
            socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
            health_check_interval=settings.REDIS_HEALTH_CHECK_INTERVAL,
        )
