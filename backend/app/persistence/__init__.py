"""持久化供应商组件包（规划文档 §3）。

import 本包即完成内置 Provider 注册（SQLite/PostgreSQL/MySQL 进 SQL 族，
Redis/Null 进 KV 族）。`ProviderRegistry.names()` 返回 SQL 族名单
（`is_relational=True`），KV 族名单用 `ProviderRegistry.kv_names()`；
两者分列是设计选择（§3.4「靠 is_relational 能力位区分用途」的注册表侧实现）。
"""

from app.persistence.base import (
    HealthStatus,
    PersistenceConfigurationError,
    PersistenceProvider,
    PoolSettings,
    ProviderCapabilities,
)

# import 即注册内置 Providers
from app.persistence.kv import null as _kv_null  # noqa: F401
from app.persistence.kv import redis as _kv_redis  # noqa: F401
from app.persistence.registry import ProviderRegistry
from app.persistence.runtime import (
    CacheHealth,
    DatabaseHealth,
    PersistenceRuntime,
    RuntimeHealth,
    build_runtime,
)
from app.persistence.sql import mysql as _sql_mysql  # noqa: F401
from app.persistence.sql import postgresql as _sql_postgresql  # noqa: F401
from app.persistence.sql import sqlite as _sql_sqlite  # noqa: F401

__all__ = [
    "CacheHealth",
    "DatabaseHealth",
    "HealthStatus",
    "PersistenceConfigurationError",
    "PersistenceProvider",
    "PersistenceRuntime",
    "PoolSettings",
    "ProviderCapabilities",
    "ProviderRegistry",
    "RuntimeHealth",
    "build_runtime",
]
