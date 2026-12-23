"""Provider 注册表（对应规划文档 §3.2 / §3.8）。

统一注册 SQL 族 Provider（`PersistenceProvider` 子类）与 KV Provider
（`KVProvider` 子类）：

- `names()`：返回 SQL 族（`is_relational=True`）Provider 名单；
- `kv_names()`：返回 KV 族 Provider 名单；
- `resolve(url, provider_hint)`：只在 SQL 族中解析数据库 Provider；
  KV Provider 由运行时按 `REDIS_URL` 是否配置直接选择，不走 resolve。

同名重复注册视为覆盖（便于测试与第三方插件重注册）。
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, ClassVar

from app.persistence.base import PersistenceConfigurationError, PersistenceProvider
from app.persistence.kv.base import KVProvider

if TYPE_CHECKING:
    from collections.abc import Sequence


class ProviderRegistry:
    """全局 Provider 注册表：register 装饰器 / names / load_plugins / resolve。"""

    _sql_providers: ClassVar[dict[str, type[PersistenceProvider]]] = {}
    _kv_providers: ClassVar[dict[str, type[KVProvider]]] = {}

    @classmethod
    def register(
        cls, provider_cls: type[PersistenceProvider] | type[KVProvider]
    ) -> type[PersistenceProvider] | type[KVProvider]:
        """注册 Provider；可作类装饰器使用。

        按基类区分入册：`PersistenceProvider` 子类进 SQL 族，
        `KVProvider` 子类进 KV 族；同名覆盖旧注册。
        """
        if issubclass(provider_cls, PersistenceProvider):
            cls._sql_providers[provider_cls.name] = provider_cls
        elif issubclass(provider_cls, KVProvider):
            cls._kv_providers[provider_cls.name] = provider_cls
        else:
            raise PersistenceConfigurationError(
                f"待注册类 {provider_cls.__name__} 既不是 PersistenceProvider 也不是 KVProvider"
            )
        return provider_cls

    @classmethod
    def names(cls) -> list[str]:
        """SQL 族 Provider 名单（注册顺序）。"""
        return list(cls._sql_providers)

    @classmethod
    def kv_names(cls) -> list[str]:
        """KV 族 Provider 名单（注册顺序）。"""
        return list(cls._kv_providers)

    @classmethod
    def load_plugins(cls, module_paths: Sequence[str]) -> None:
        """加载第三方 Provider 模块（import 即注册），失败给出明确错误。"""
        for module_path in module_paths:
            path = module_path.strip()
            if not path:
                continue
            try:
                importlib.import_module(path)
            except ImportError as exc:
                raise PersistenceConfigurationError(
                    f"DB_PROVIDER_PLUGINS 模块 {path!r} 导入失败: {exc}"
                ) from exc

    @classmethod
    def resolve(cls, url: str, provider_hint: str | None = None) -> PersistenceProvider:
        """解析 URL 对应的 SQL Provider。

        规则（§3.2）：
        1. `provider_hint`（env `DB_PROVIDER`）优先，按名字精确命中；
        2. 否则遍历 SQL 族按 `accepts(url)` 匹配；
        3. 多个 Provider 命中且无 hint → 配置异常（提示用 DB_PROVIDER 消歧）；
        4. 未命中 → 配置异常（列出已注册 scheme）。
        """
        hint = provider_hint.strip() if provider_hint else ""
        if hint:
            provider_cls = cls._sql_providers.get(hint)
            if provider_cls is None:
                raise PersistenceConfigurationError(
                    f"DB_PROVIDER={hint!r} 未注册；已注册: {cls.names()}"
                )
            return provider_cls()

        matched = [
            provider_cls
            for provider_cls in cls._sql_providers.values()
            if provider_cls.accepts(url)
        ]
        if not matched:
            raise PersistenceConfigurationError(
                f"无法为 URL {url!r} 匹配 PersistenceProvider；"
                f"已注册: {cls.names()}（可设置 DB_PROVIDER 显式指定）"
            )
        if len(matched) > 1:
            names = [provider_cls.name for provider_cls in matched]
            raise PersistenceConfigurationError(
                f"URL {url!r} 同时匹配多个 Provider {names}；请设置 DB_PROVIDER 消歧"
            )
        return matched[0]()
