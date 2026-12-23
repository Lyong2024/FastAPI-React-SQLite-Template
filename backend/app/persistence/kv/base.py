"""KV Provider SPI（对应规划文档 §3.2 / §3.4 的 redis 与 null 两实现）。

KV 设施为可选：未配置 `REDIS_URL` 时运行时使用 `NullKVProvider` 降级，
所有客户端方法统一把连接类异常包装为 `KVUnavailableError`，
上层缓存设施（denylist/限流/权限缓存）捕获后走退化路径。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, ClassVar, Protocol, runtime_checkable

if TYPE_CHECKING:
    from app.persistence.config import KVPoolSettings


class KVUnavailableError(RuntimeError):
    """KV 设施不可用（连接失败/驱动缺失等）；上层应降级而非中断业务。"""


@runtime_checkable
class KVClient(Protocol):
    """KV 客户端契约：字符串值 + 可选 TTL（秒）。"""

    def get(self, key: str) -> str | None:
        """读取键值；不存在返回 None。"""

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        """写入键值；ttl 为秒，None 表示不过期。"""

    def delete(self, key: str) -> None:
        """删除键；不存在时静默。"""

    def incr(self, key: str) -> int | None:
        """原子自增 1；不可用时返回 None（降级路径自行处理）。"""

    def expire(self, key: str, ttl: int) -> bool:
        """设置过期时间（秒）。"""

    def ttl(self, key: str) -> int:
        """剩余生存时间（秒）；-1 永不过期，-2 键不存在。"""

    def exists(self, key: str) -> bool:
        """键是否存在。"""

    def ping(self) -> bool:
        """连通性探活。"""

    def close(self) -> None:
        """释放连接池资源。"""


class KVProvider(ABC):
    """KV 供应商 SPI：按 URL 构建客户端；与 SQL Provider 互相独立。"""

    name: ClassVar[str]

    @abstractmethod
    def create_client(self, url: str, *, pool: KVPoolSettings) -> KVClient:
        """构建 KV 客户端；连接失败或驱动缺失抛 `KVUnavailableError`。"""
