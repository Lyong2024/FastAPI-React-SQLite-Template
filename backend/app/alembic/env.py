"""Alembic 环境（对应规划文档 §3.5）：经 ProviderRegistry 解析 URL/Engine。

- `target_metadata` 指向 `persistence/sql/tables.py` 的独立 MetaData；
- 在线/离线模式均使用 Provider 规范化后的 URL；
- `render_as_batch` 由 Provider 能力位决定（SQLite 为 True）。
"""

from logging.config import fileConfig

from alembic import context

from app.core.config import settings
from app.persistence import ProviderRegistry
from app.persistence.config import DatabaseConfig
from app.persistence.sql import tables

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
assert config.config_file_name is not None
fileConfig(config.config_file_name)

target_metadata = tables.Base.metadata


def _resolve_provider():
    """加载插件并解析 Provider + 规范化 URL（离线/在线共用）。"""
    db_config = DatabaseConfig.from_settings(settings)
    ProviderRegistry.load_plugins(db_config.plugin_modules)
    provider = ProviderRegistry.resolve(
        str(settings.DATABASE_URL), settings.DB_PROVIDER
    )
    url = provider.normalize_url(str(settings.DATABASE_URL))
    return provider, url, db_config


def run_migrations_offline():
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    provider, url, _db_config = _resolve_provider()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        render_as_batch=provider.migration_render_as_batch(),
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    provider, url, db_config = _resolve_provider()
    connectable = provider.create_engine(
        url,
        pool=db_config.pool,
        echo=False,
        extra=db_config.extra_for(provider.name),
    )
    provider.configure_engine_events(connectable)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=provider.migration_render_as_batch(),
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()