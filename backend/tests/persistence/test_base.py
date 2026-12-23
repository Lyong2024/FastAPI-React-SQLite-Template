"""base.py SPI 结构与默认行为（§3.2 逐字段）。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields
from typing import Any, ClassVar

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.persistence.base import (
    HealthStatus,
    PersistenceProvider,
    PoolSettings,
    ProviderCapabilities,
)


class _MinimalProvider(PersistenceProvider):
    name: ClassVar[str] = "minimal"
    _caps: ClassVar[ProviderCapabilities] = ProviderCapabilities(
        name="minimal", dialect="minimal", schemes=(), requires_batch_ddl=True
    )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._caps

    @classmethod
    def accepts(cls, url: str) -> bool:
        return url.startswith("minimal://")

    def normalize_url(self, url: str) -> str:
        return url.replace("minimal://", "minimalx://")

    def create_engine(
        self, url: str, *, pool: PoolSettings, echo: bool, extra: Mapping[str, Any]
    ) -> Engine:
        return create_engine("sqlite://")

    def health_check(self, engine: Engine) -> HealthStatus:
        return HealthStatus(healthy=True, latency_ms=1.0)


def test_pool_settings_defaults() -> None:
    pool = PoolSettings()
    assert (
        pool.pool_size,
        pool.max_overflow,
        pool.pool_timeout,
        pool.pool_recycle,
        pool.pool_pre_ping,
        pool.pool_use_lifo,
        pool.connect_timeout,
    ) == (5, 10, 30, 1800, True, False, 5)


def test_provider_capabilities_defaults() -> None:
    caps = ProviderCapabilities(name="x", dialect="x", schemes=("x://",))
    assert caps.is_relational is True
    assert caps.supports_transactions is True
    assert caps.supports_savepoints is True
    assert caps.supports_returning is True
    assert caps.supports_json is True
    assert caps.requires_batch_ddl is False
    assert caps.async_capable is False


def test_dataclasses_frozen_slots() -> None:
    for cls in (PoolSettings, ProviderCapabilities, HealthStatus):
        # `__dataclass_params__` 不在 typeshed 中，动态读取以验证 frozen=True
        params: Any = getattr(cls, "__dataclass_params__")  # noqa: B009
        assert params.frozen is True
        assert hasattr(cls, "__slots__")


def test_minimal_provider_defaults() -> None:
    provider = _MinimalProvider()
    assert provider.migration_render_as_batch() is True
    engine = create_engine("sqlite://")
    session_factory = provider.create_session_factory(engine)
    assert session_factory.kw["autoflush"] is False
    assert session_factory.kw["expire_on_commit"] is False
    provider.dispose(engine)
    assert provider.accepts("minimal://x") is True
    assert provider.normalize_url("minimal://x") == "minimalx://x"


def test_field_names_match_spec() -> None:
    assert [f.name for f in fields(PoolSettings)] == [
        "pool_size",
        "max_overflow",
        "pool_timeout",
        "pool_recycle",
        "pool_pre_ping",
        "pool_use_lifo",
        "connect_timeout",
    ]
    assert [f.name for f in fields(ProviderCapabilities)] == [
        "name",
        "dialect",
        "schemes",
        "is_relational",
        "supports_transactions",
        "supports_savepoints",
        "supports_returning",
        "supports_json",
        "requires_batch_ddl",
        "async_capable",
    ]
    assert [f.name for f in fields(HealthStatus)] == [
        "healthy",
        "latency_ms",
        "detail",
    ]


def test_abc_cannot_instantiate() -> None:
    with pytest.raises(TypeError):
        PersistenceProvider()  # type: ignore[abstract]
