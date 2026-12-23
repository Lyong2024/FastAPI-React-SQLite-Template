"""build_runtime 装配、健康聚合与 create_uow 降级路径（§3.5）。"""

from __future__ import annotations

import importlib.util
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, ClassVar

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import settings
from app.persistence.base import (
    HealthStatus,
    PersistenceProvider,
    PoolSettings,
    ProviderCapabilities,
)
from app.persistence.kv.base import KVClient, KVProvider, KVUnavailableError
from app.persistence.kv.null import NullKVClient, NullKVProvider
from app.persistence.runtime import PersistenceRuntime, build_runtime

if TYPE_CHECKING:
    from app.core.config import Settings
    from app.persistence.config import KVPoolSettings


class _UnhealthyProvider(PersistenceProvider):
    """健康检查恒为不健康的测试 Provider。"""

    name: ClassVar[str] = "rt_test_unhealthy"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, dialect="x", schemes=("x://",))

    @classmethod
    def accepts(cls, url: str) -> bool:
        return url.startswith("rt://")

    def normalize_url(self, url: str) -> str:
        return url

    def create_engine(
        self, url: str, *, pool: PoolSettings, echo: bool, extra: Mapping[str, Any]
    ) -> Engine:
        return create_engine("sqlite://")

    def health_check(self, engine: Engine) -> HealthStatus:
        return HealthStatus(healthy=False, latency_ms=1.0, detail="强制失败")


class _FailingKVClient:
    """ping 恒抛 KVUnavailableError 的测试客户端。"""

    def get(self, key: str) -> None:
        return None

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        return None

    def delete(self, key: str) -> None:
        return None

    def incr(self, key: str) -> None:
        return None

    def expire(self, key: str, ttl: int) -> bool:
        return False

    def ttl(self, key: str) -> int:
        return -2

    def exists(self, key: str) -> bool:
        return False

    def ping(self) -> bool:
        raise KVUnavailableError("缓存不可达")

    def close(self) -> None:
        return None


class _FailingKVProvider(KVProvider):
    name: ClassVar[str] = "rt_test_failing_kv"

    def create_client(self, url: str, *, pool: KVPoolSettings) -> KVClient:
        return _FailingKVClient()


def _memory_settings() -> Settings:
    return settings.model_copy(update={"DATABASE_URL": "sqlite://", "REDIS_URL": ""})


def _runtime_with_unhealthy_db() -> PersistenceRuntime:
    provider = _UnhealthyProvider()
    engine = provider.create_engine("rt://x", pool=PoolSettings(), echo=False, extra={})
    return PersistenceRuntime(
        provider=provider,
        engine=engine,
        session_factory=provider.create_session_factory(engine),
        kv_provider=NullKVProvider(),
        kv_client=NullKVClient(),
    )


def test_build_runtime_ok_with_null_cache() -> None:
    runtime = build_runtime(_memory_settings())
    try:
        health = runtime.health()
        assert health.status == "ok"
        assert health.database.provider == "sqlite"
        assert health.database.healthy is True
        assert health.database.latency_ms >= 0
        assert health.cache.enabled is False
        assert health.cache.provider == "null"
        assert health.cache.healthy is False
    finally:
        runtime.dispose()


def test_degraded_when_db_unhealthy() -> None:
    """DB 不健康 → status=degraded（HTTP 层仍 200，见 health 端点测试）。"""
    runtime = _runtime_with_unhealthy_db()
    try:
        health = runtime.health()
        assert health.status == "degraded"
        assert health.database.healthy is False
        assert health.database.detail == "强制失败"
    finally:
        runtime.dispose()


def test_cache_unavailable_detail() -> None:
    """KV ping 抛 KVUnavailableError → cache.healthy=False 且携带 detail。"""
    provider = _UnhealthyProvider()
    engine = provider.create_engine("rt://x", pool=PoolSettings(), echo=False, extra={})
    runtime = PersistenceRuntime(
        provider=provider,
        engine=engine,
        session_factory=provider.create_session_factory(engine),
        kv_provider=_FailingKVProvider(),
        kv_client=_FailingKVClient(),
    )
    try:
        health = runtime.health()
        assert health.cache.enabled is True
        assert health.cache.healthy is False
        assert health.cache.detail == "缓存不可达"
    finally:
        runtime.dispose()


def test_create_uow() -> None:
    """B3 交付前抛清晰 RuntimeError；交付后返回可用 UoW。"""
    runtime = build_runtime(_memory_settings())
    try:
        if importlib.util.find_spec("app.repositories.sql.uow") is None:
            with pytest.raises(RuntimeError, match="B3"):
                runtime.create_uow()
        else:
            assert runtime.create_uow() is not None
    finally:
        runtime.dispose()
