"""DatabaseConfig / KVPoolSettings 由 Settings 派生（§3.4 / §7）。"""

from __future__ import annotations

from app.core.config import settings
from app.persistence.config import DatabaseConfig, KVPoolSettings


def test_database_config_mapping() -> None:
    config = DatabaseConfig.from_settings(settings)
    assert config.pool.pool_size == settings.DB_POOL_SIZE
    assert config.pool.max_overflow == settings.DB_MAX_OVERFLOW
    assert config.pool.connect_timeout == settings.DB_CONNECT_TIMEOUT
    assert config.echo == settings.DB_ECHO
    assert config.provider_hint == (settings.DB_PROVIDER or None)
    assert config.journal_mode == settings.SQLITE_JOURNAL_MODE
    assert config.busy_timeout_ms == settings.SQLITE_BUSY_TIMEOUT_MS
    assert config.synchronous == settings.SQLITE_SYNCHRONOUS
    assert config.foreign_keys == settings.SQLITE_FOREIGN_KEYS


def test_database_config_overrides_and_plugins() -> None:
    updated = settings.model_copy(
        update={
            "DB_PROVIDER": "",
            "DB_PROVIDER_PLUGINS": "a, b ,,",
            "SQLITE_JOURNAL_MODE": "DELETE",
            "DB_POOL_SIZE": 7,
        }
    )
    config = DatabaseConfig.from_settings(updated)
    assert config.provider_hint is None
    assert config.plugin_modules == ("a", "b")
    assert config.journal_mode == "DELETE"
    assert config.pool.pool_size == 7


def test_extra_for_provider_scoped() -> None:
    """extra 仅 SQLite 消费 PRAGMA 参数；其余 Provider 返回空。"""
    config = DatabaseConfig.from_settings(settings)
    assert config.extra_for("sqlite") == {
        "journal_mode": config.journal_mode,
        "busy_timeout_ms": config.busy_timeout_ms,
        "synchronous": config.synchronous,
        "foreign_keys": config.foreign_keys,
    }
    assert config.extra_for("postgresql") == {}
    assert config.extra_for("mysql") == {}


def test_kv_pool_settings_mapping() -> None:
    kv = KVPoolSettings.from_settings(settings)
    assert kv.url == settings.REDIS_URL
    assert kv.max_connections == settings.REDIS_MAX_CONNECTIONS
    assert kv.socket_timeout == settings.REDIS_SOCKET_TIMEOUT
    assert kv.socket_connect_timeout == settings.REDIS_SOCKET_CONNECT_TIMEOUT
    assert kv.health_check_interval == settings.REDIS_HEALTH_CHECK_INTERVAL

    updated = settings.model_copy(update={"REDIS_URL": "redis://localhost:6379/0"})
    assert KVPoolSettings.from_settings(updated).url == "redis://localhost:6379/0"
