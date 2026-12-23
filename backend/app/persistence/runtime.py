"""持久化运行时（对应规划文档 §3.2 PersistenceRuntime / §3.5 装配流程）。

`build_runtime(settings)` 是 S3/S4/S6 依赖的硬接口：
lifespan 启动时构建并存入 `app.state.runtime`，关闭时 `dispose()`。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.persistence.base import HealthStatus, PersistenceProvider
from app.persistence.config import DatabaseConfig, KVPoolSettings
from app.persistence.kv.base import KVClient, KVProvider, KVUnavailableError
from app.persistence.kv.null import NullKVProvider
from app.persistence.kv.redis import RedisKVProvider
from app.persistence.registry import ProviderRegistry

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session, sessionmaker

    from app.core.config import Settings


@dataclass(frozen=True, slots=True)
class DatabaseHealth:
    """数据库健康摘要（`/utils/health/` 的 database 字段）。"""

    provider: str
    healthy: bool
    latency_ms: float
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class CacheHealth:
    """缓存健康摘要（`/utils/health/` 的 cache 字段）。"""

    enabled: bool
    provider: str
    healthy: bool
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class RuntimeHealth:
    """运行时聚合健康：数据库不健康 → status="degraded"（HTTP 仍 200）。"""

    status: str
    database: DatabaseHealth
    cache: CacheHealth


@dataclass(slots=True)
class PersistenceRuntime:
    """显式持久化运行时对象（可测试注入，无 import 副作用）。"""

    provider: PersistenceProvider
    engine: Engine
    session_factory: sessionmaker[Session]
    kv_provider: KVProvider
    kv_client: KVClient

    def create_uow(self) -> Any:
        """构建 `SqlAlchemyUnitOfWork`（B3 批次交付）。

        延迟导入 `app.repositories.sql.uow`，避免本批循环依赖；
        模块缺失时抛清晰错误。返回类型为 `UnitOfWork` 协议
        （`app.repositories.ports`，B3 引入）。
        """
        try:
            from app.repositories.sql.uow import SqlAlchemyUnitOfWork
        except ImportError as exc:
            raise RuntimeError(
                "app.repositories.sql.uow.SqlAlchemyUnitOfWork 尚不可用"
                "（B3 批次交付）；create_uow 依赖其存在"
            ) from exc
        return SqlAlchemyUnitOfWork(self.session_factory)

    def health(self) -> RuntimeHealth:
        """聚合数据库 + KV 健康状态。"""
        db_status: HealthStatus = self.provider.health_check(self.engine)
        database = DatabaseHealth(
            provider=self.provider.name,
            healthy=db_status.healthy,
            latency_ms=db_status.latency_ms,
            detail=db_status.detail,
        )
        cache: CacheHealth
        try:
            cache = CacheHealth(
                enabled=self.kv_provider.name != NullKVProvider.name,
                provider=self.kv_provider.name,
                healthy=self.kv_client.ping(),
            )
        except KVUnavailableError as exc:
            cache = CacheHealth(
                enabled=True,
                provider=self.kv_provider.name,
                healthy=False,
                detail=str(exc),
            )
        return RuntimeHealth(
            status="ok" if database.healthy else "degraded",
            database=database,
            cache=cache,
        )

    def dispose(self) -> None:
        """释放引擎连接池与 KV 客户端。"""
        self.provider.dispose(self.engine)
        self.kv_client.close()


def build_runtime(settings: Settings) -> PersistenceRuntime:
    """按 §3.5 装配流程构建运行时：插件 → resolve → engine → KV → 组装。"""
    config = DatabaseConfig.from_settings(settings)
    ProviderRegistry.load_plugins(config.plugin_modules)
    provider = ProviderRegistry.resolve(
        str(settings.DATABASE_URL), config.provider_hint
    )
    engine = provider.create_engine(
        str(settings.DATABASE_URL),
        pool=config.pool,
        echo=config.echo,
        extra=config.extra_for(provider.name),
    )
    provider.configure_engine_events(engine)

    kv_provider: KVProvider = (
        RedisKVProvider() if settings.REDIS_URL else NullKVProvider()
    )
    kv_client = kv_provider.create_client(
        settings.REDIS_URL, pool=KVPoolSettings.from_settings(settings)
    )

    return PersistenceRuntime(
        provider=provider,
        engine=engine,
        session_factory=provider.create_session_factory(engine),
        kv_provider=kv_provider,
        kv_client=kv_client,
    )
