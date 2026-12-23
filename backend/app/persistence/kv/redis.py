"""Redis KV Provider（对应规划文档 §3.4 redis 行）。

- `ConnectionPool.from_url` 带 max_connections/socket_timeout/
  socket_connect_timeout/health_check_interval/decode_responses=True；
- `redis` 延迟导入：未安装 redis extra 时不影响应用启动，
  仅在真正构建客户端时报错；
- 所有 redis 异常（连接失败/超时/协议错误）统一包装为 `KVUnavailableError`，
  上层缓存设施据此走退化路径。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, cast

from app.persistence.kv.base import KVClient, KVProvider, KVUnavailableError
from app.persistence.registry import ProviderRegistry

if TYPE_CHECKING:
    from redis import Redis

    from app.persistence.config import KVPoolSettings


class _RedisKVClient:
    """redis-py 客户端包装：异常统一转 `KVUnavailableError`。"""

    def __init__(self, redis_client: Redis) -> None:
        self._redis = redis_client

    def _wrap(self, func: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - redis 异常族宽捕获后统一降级
            from redis.exceptions import RedisError

            if isinstance(exc, RedisError):
                raise KVUnavailableError(f"Redis 操作失败: {exc}") from exc
            raise

    def get(self, key: str) -> str | None:
        return cast("str | None", self._wrap(self._redis.get, key))

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        self._wrap(self._redis.set, key, value, ex=ttl)

    def delete(self, key: str) -> None:
        self._wrap(self._redis.delete, key)

    def incr(self, key: str) -> int | None:
        return cast("int | None", self._wrap(self._redis.incr, key))

    def expire(self, key: str, ttl: int) -> bool:
        return bool(self._wrap(self._redis.expire, key, ttl))

    def ttl(self, key: str) -> int:
        return int(self._wrap(self._redis.ttl, key))

    def exists(self, key: str) -> bool:
        return bool(self._wrap(self._redis.exists, key))

    def ping(self) -> bool:
        return bool(self._wrap(self._redis.ping))

    def close(self) -> None:
        self._wrap(self._redis.close)


@ProviderRegistry.register
class RedisKVProvider(KVProvider):
    """Redis KV Provider：按 `REDIS_URL` 构建带池客户端。"""

    name: ClassVar[str] = "redis"

    def create_client(self, url: str, *, pool: KVPoolSettings) -> KVClient:
        """构建 Redis 客户端；URL 非法或驱动缺失抛 `KVUnavailableError`。"""
        try:
            from redis import ConnectionPool, Redis
        except ImportError as exc:
            raise KVUnavailableError(
                "缺少 redis 驱动；请先安装: uv sync --extra redis"
            ) from exc
        try:
            connection_pool = ConnectionPool.from_url(
                url,
                max_connections=pool.max_connections,
                socket_timeout=pool.socket_timeout,
                socket_connect_timeout=pool.socket_connect_timeout,
                health_check_interval=pool.health_check_interval,
                decode_responses=True,
            )
        except ValueError as exc:
            raise KVUnavailableError(f"REDIS_URL 非法: {exc}") from exc
        return _RedisKVClient(Redis(connection_pool=connection_pool))
