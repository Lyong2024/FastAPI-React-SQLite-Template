"""ProviderRegistry 注册与解析规则（§3.2 / §3.8）。"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

import pytest
from sqlalchemy.engine import Engine

from app.persistence.base import (
    HealthStatus,
    PersistenceConfigurationError,
    PersistenceProvider,
    PoolSettings,
    ProviderCapabilities,
)
from app.persistence.registry import ProviderRegistry


class _HintedProvider(PersistenceProvider):
    """仅按名字 hint 命中的测试 Provider。"""

    name: ClassVar[str] = "reg_test_hinted"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, dialect="x", schemes=("x://",))

    @classmethod
    def accepts(cls, url: str) -> bool:
        return False

    def normalize_url(self, url: str) -> str:
        return url

    def create_engine(
        self, url: str, *, pool: PoolSettings, echo: bool, extra: Mapping[str, Any]
    ) -> Engine:
        raise NotImplementedError

    def health_check(self, engine: Engine) -> HealthStatus:
        return HealthStatus(healthy=True, latency_ms=0.0)


class _AmbigA(PersistenceProvider):
    """ambig:// 双命中测试 Provider（A）。"""

    name: ClassVar[str] = "reg_test_ambig_a"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, dialect="x", schemes=("ambig://",))

    @classmethod
    def accepts(cls, url: str) -> bool:
        return url.startswith("ambig://")

    def normalize_url(self, url: str) -> str:
        return url

    def create_engine(
        self, url: str, *, pool: PoolSettings, echo: bool, extra: Mapping[str, Any]
    ) -> Engine:
        raise NotImplementedError

    def health_check(self, engine: Engine) -> HealthStatus:
        return HealthStatus(healthy=True, latency_ms=0.0)


class _AmbigB(_AmbigA):
    """ambig:// 双命中测试 Provider（B，与 A 同时匹配）。"""

    name: ClassVar[str] = "reg_test_ambig_b"


def test_builtin_registered() -> None:
    names = ProviderRegistry.names()
    assert {"sqlite", "postgresql", "mysql"} <= set(names)
    assert {"null", "redis"} <= set(ProviderRegistry.kv_names())


def test_hint_priority() -> None:
    """hint 精确命中时优先于 accepts 匹配（即使 URL 属于其他 Provider）。"""
    ProviderRegistry.register(_HintedProvider)
    provider = ProviderRegistry.resolve("sqlite://", provider_hint="reg_test_hinted")
    assert provider.name == "reg_test_hinted"


def test_accepts_matching_without_hint() -> None:
    assert ProviderRegistry.resolve("postgresql://u@h/db").name == "postgresql"
    assert ProviderRegistry.resolve("mysql://u@h/db").name == "mysql"
    assert ProviderRegistry.resolve("sqlite:///x.db").name == "sqlite"


def test_ambiguous_without_hint_errors() -> None:
    """多命中且无 hint → 配置异常提示消歧；带 hint 可消歧。"""
    ProviderRegistry.register(_AmbigA)
    ProviderRegistry.register(_AmbigB)
    with pytest.raises(PersistenceConfigurationError, match="消歧"):
        ProviderRegistry.resolve("ambig://x")
    resolved = ProviderRegistry.resolve("ambig://x", provider_hint="reg_test_ambig_b")
    assert resolved.name == "reg_test_ambig_b"


def test_unknown_scheme_and_hint_errors() -> None:
    with pytest.raises(PersistenceConfigurationError, match="无法为 URL"):
        ProviderRegistry.resolve("nosuchscheme://x")
    with pytest.raises(PersistenceConfigurationError, match="未注册"):
        ProviderRegistry.resolve("sqlite://", provider_hint="reg_test_missing")


def test_register_rejects_unrelated_class() -> None:
    class NotAProvider:
        name = "reg_test_not_a_provider"

    with pytest.raises(PersistenceConfigurationError, match="既不是"):
        ProviderRegistry.register(NotAProvider)  # type: ignore[arg-type]


_PLUGIN_SOURCE = """\
from typing import ClassVar

from app.persistence.base import (
    HealthStatus,
    PersistenceProvider,
    ProviderCapabilities,
)
from app.persistence.registry import ProviderRegistry


@ProviderRegistry.register
class PluginProvider(PersistenceProvider):
    name: ClassVar[str] = "reg_test_plugin"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, dialect="x", schemes=("plug://",))

    @classmethod
    def accepts(cls, url: str) -> bool:
        return url.startswith("plug://")

    def normalize_url(self, url: str) -> str:
        return url

    def create_engine(self, url, *, pool, echo, extra):
        raise NotImplementedError

    def health_check(self, engine) -> HealthStatus:
        return HealthStatus(healthy=True, latency_ms=0.0)
"""


def test_load_plugins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """插件模块 import 即注册；缺失模块给出明确错误。"""
    module_file = tmp_path / "reg_test_plugin_mod.py"
    module_file.write_text(_PLUGIN_SOURCE, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))

    ProviderRegistry.load_plugins(["reg_test_plugin_mod"])
    assert "reg_test_plugin" in ProviderRegistry.names()

    with pytest.raises(PersistenceConfigurationError, match="导入失败"):
        ProviderRegistry.load_plugins(["definitely_missing_module_xyz"])
