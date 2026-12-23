"""FakeProvider 开放性验收（规划文档 §3.8 / AC-DB-06）。

验证内核零改动即可扩展新数据库 Provider：
1. `@ProviderRegistry.register` 类装饰器注册 → `resolve("fake://x")` 命中；
2. `DB_PROVIDER_PLUGINS` 指定第三方模块路径 → `load_plugins` 完成注册。

> LEAD 备注（2026-12-20）：本文件为 S1 批次收尾的 LEAD 补写（S1 会话停止无法
> 再交付；其余 B1 文件均为 S1 产出）。注册表无 unregister 接口，测试通过
> fixture 在结束后从 `_sql_providers` 移除 "fake" 键，避免污染同进程其他用例。
"""

from __future__ import annotations

from collections.abc import Generator, Mapping
from pathlib import Path
from typing import Any, ClassVar

import pytest
from sqlalchemy import create_engine

from app.persistence.base import (
    HealthStatus,
    PersistenceConfigurationError,
    PersistenceProvider,
    PoolSettings,
    ProviderCapabilities,
)
from app.persistence.registry import ProviderRegistry


class FakeProvider(PersistenceProvider):
    """fake:// scheme 的演示 Provider（仅用于开放性验证）。"""

    name: ClassVar[str] = "fake"

    _caps: ClassVar[ProviderCapabilities] = ProviderCapabilities(
        name="fake",
        dialect="fake",
        schemes=("fake://",),
        requires_batch_ddl=True,
    )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._caps

    @classmethod
    def accepts(cls, url: str) -> bool:
        return url.startswith("fake://")

    def normalize_url(self, url: str) -> str:
        return url

    def create_engine(
        self,
        url: str,
        *,
        pool: PoolSettings,
        echo: bool,
        extra: Mapping[str, Any],
    ) -> Any:
        return create_engine("sqlite://", pool_pre_ping=pool.pool_pre_ping)

    def health_check(self, engine: Any) -> HealthStatus:
        return HealthStatus(healthy=True, latency_ms=0.1)


@pytest.fixture()
def _cleanup_fake_registration() -> Generator[None]:
    """结束后从注册表移除 fake，避免污染同进程其他用例。"""
    yield
    ProviderRegistry._sql_providers.pop("fake", None)  # noqa: SLF001


def test_register_decorator_then_resolve(_cleanup_fake_registration: None) -> None:
    ProviderRegistry.register(FakeProvider)
    assert "fake" in ProviderRegistry.names()

    provider = ProviderRegistry.resolve("fake://anything")
    assert isinstance(provider, FakeProvider)
    assert provider.name == "fake"
    assert provider.migration_render_as_batch() is True

    # hint 消歧：DB_PROVIDER=fake 直接命中
    assert isinstance(ProviderRegistry.resolve("whatever://x", "fake"), FakeProvider)


def test_resolve_unknown_scheme_error(_cleanup_fake_registration: None) -> None:
    with pytest.raises(PersistenceConfigurationError):
        ProviderRegistry.resolve("nosuchscheme://x")


def test_load_plugins_via_module_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _cleanup_fake_registration: None
) -> None:
    """第三方模块经 DB_PROVIDER_PLUGINS 加载即注册（import 即注册）。"""
    module_file = tmp_path / "fake_provider_plugin.py"
    module_file.write_text(
        "from tests.persistence.test_fake_provider import FakeProvider\n"
        "from app.persistence.registry import ProviderRegistry\n"
        "ProviderRegistry.register(FakeProvider)\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    ProviderRegistry.load_plugins(["fake_provider_plugin"])
    assert "fake" in ProviderRegistry.names()
    assert isinstance(ProviderRegistry.resolve("fake://x"), FakeProvider)


def test_load_plugins_missing_module_error() -> None:
    with pytest.raises(PersistenceConfigurationError):
        ProviderRegistry.load_plugins(["no_such_plugin_module_xyz"])
