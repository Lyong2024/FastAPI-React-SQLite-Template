"""Null KV Provider（对应规划文档 §3.4 null 行）。

未配置 `REDIS_URL` 时的降级实现：所有操作 no-op 或返回固定值，
保证业务在纯 SQLite 环境下正常运行（缓存设施退化为直查 DB）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from app.persistence.kv.base import KVClient, KVProvider
from app.persistence.registry import ProviderRegistry

if TYPE_CHECKING:
    from app.persistence.config import KVPoolSettings


class NullKVClient:
    """空 KV 客户端：get→None、写→no-op、incr→None、ping→False。"""

    def get(self, key: str) -> str | None:
        return None

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        return None

    def delete(self, key: str) -> None:
        return None

    def incr(self, key: str) -> int | None:
        return None

    def expire(self, key: str, ttl: int) -> bool:
        return False

    def ttl(self, key: str) -> int:
        return -2  # 与 redis 语义一致：键不存在

    def exists(self, key: str) -> bool:
        return False

    def ping(self) -> bool:
        return False

    def close(self) -> None:
        return None


@ProviderRegistry.register
class NullKVProvider(KVProvider):
    """空 KV Provider：始终返回 `NullKVClient`。"""

    name: ClassVar[str] = "null"

    def create_client(self, url: str, *, pool: KVPoolSettings) -> KVClient:
        return NullKVClient()
