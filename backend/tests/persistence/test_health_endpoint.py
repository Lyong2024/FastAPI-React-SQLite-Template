"""`/utils/health/` 端点形状与降级路径（AC-DB-08）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.api.routes.utils import router
from app.core.config import settings
from app.persistence.base import (
    HealthStatus,
    PersistenceProvider,
    PoolSettings,
    ProviderCapabilities,
)
from app.persistence.kv.null import NullKVClient, NullKVProvider
from app.persistence.runtime import PersistenceRuntime, build_runtime


class _UnhealthyProvider(PersistenceProvider):
    """健康检查恒为不健康的测试 Provider。"""

    name: ClassVar[str] = "ht_test_unhealthy"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, dialect="x", schemes=("x://",))

    @classmethod
    def accepts(cls, url: str) -> bool:
        return url.startswith("ht://")

    def normalize_url(self, url: str) -> str:
        return url

    def create_engine(
        self, url: str, *, pool: PoolSettings, echo: bool, extra: Mapping[str, Any]
    ) -> Engine:
        return create_engine("sqlite://")

    def health_check(self, engine: Engine) -> HealthStatus:
        return HealthStatus(healthy=False, latency_ms=1.0, detail="强制失败")


def _mini_app(runtime: PersistenceRuntime) -> FastAPI:
    app = FastAPI()
    app.state.runtime = runtime
    app.include_router(router)
    return app


def test_health_endpoint_shape() -> None:
    runtime = build_runtime(
        settings.model_copy(update={"DATABASE_URL": "sqlite://", "REDIS_URL": ""})
    )
    try:
        client = TestClient(_mini_app(runtime))
        response = client.get("/utils/health/")
        assert response.status_code == 200
        body: dict[str, Any] = response.json()
        assert body["status"] == "ok"
        assert body["database"]["provider"] == "sqlite"
        assert body["database"]["healthy"] is True
        assert isinstance(body["database"]["latency_ms"], float)
        assert body["cache"] == {
            "enabled": False,
            "provider": "null",
            "healthy": False,
        }
    finally:
        runtime.dispose()


def test_health_endpoint_degraded_still_200() -> None:
    """DB 不健康 → status=degraded 但 HTTP 仍 200。"""
    provider = _UnhealthyProvider()
    engine = provider.create_engine("ht://x", pool=PoolSettings(), echo=False, extra={})
    runtime = PersistenceRuntime(
        provider=provider,
        engine=engine,
        session_factory=provider.create_session_factory(engine),
        kv_provider=NullKVProvider(),
        kv_client=NullKVClient(),
    )
    try:
        client = TestClient(_mini_app(runtime))
        response = client.get("/utils/health/")
        assert response.status_code == 200
        body: dict[str, Any] = response.json()
        assert body["status"] == "degraded"
        assert body["database"]["healthy"] is False
    finally:
        runtime.dispose()
