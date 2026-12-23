"""Redis KV Provider：池参数、延迟导入与异常包装（§3.4 redis 行）。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from redis.exceptions import RedisError

from app.persistence.config import KVPoolSettings
from app.persistence.kv.base import KVUnavailableError
from app.persistence.kv.redis import RedisKVProvider, _RedisKVClient

_POOL = KVPoolSettings(
    url="redis://localhost:6379/0",
    max_connections=7,
    socket_timeout=1.5,
    socket_connect_timeout=0.5,
    health_check_interval=15,
)


def test_connection_pool_parameters() -> None:
    """create_client 构建的连接池携带 §3.4 全部参数（不真正连接）。"""
    client = RedisKVProvider().create_client("redis://localhost:6379/0", pool=_POOL)
    connection_pool = client._redis.connection_pool  # type: ignore[attr-defined]
    assert connection_pool.max_connections == 7
    assert connection_pool.connection_kwargs["socket_timeout"] == 1.5
    assert connection_pool.connection_kwargs["socket_connect_timeout"] == 0.5
    assert connection_pool.connection_kwargs["health_check_interval"] == 15
    assert connection_pool.connection_kwargs["decode_responses"] is True
    client.close()


def test_invalid_url_raises() -> None:
    with pytest.raises(KVUnavailableError):
        RedisKVProvider().create_client("redis://localhost:abc/0", pool=_POOL)


def test_ping_unreachable_wrapped() -> None:
    """指向未监听端口：连接异常统一包装为 KVUnavailableError。"""
    tight = KVPoolSettings(
        url="redis://localhost:6399/0",
        socket_timeout=0.5,
        socket_connect_timeout=0.5,
    )
    client = RedisKVProvider().create_client("redis://localhost:6399/0", pool=tight)
    try:
        with pytest.raises(KVUnavailableError):
            client.ping()
    finally:
        client.close()


class _FakeRedis:
    """假 redis 客户端：按 fail 开关返回值或抛 RedisError。"""

    def __init__(self, fail: bool) -> None:
        self._fail = fail

    def _maybe_fail(self) -> None:
        if self._fail:
            raise RedisError("boom")

    def get(self, key: str) -> Any:
        self._maybe_fail()
        return f"value:{key}"

    def set(self, key: str, value: str, ex: int | None = None) -> Any:
        self._maybe_fail()
        return True

    def delete(self, key: str) -> Any:
        self._maybe_fail()
        return 1

    def incr(self, key: str) -> Any:
        self._maybe_fail()
        return 3

    def expire(self, key: str, ttl: int) -> Any:
        self._maybe_fail()
        return True

    def ttl(self, key: str) -> Any:
        self._maybe_fail()
        return 99

    def exists(self, key: str) -> Any:
        self._maybe_fail()
        return 1

    def ping(self) -> Any:
        self._maybe_fail()
        return True

    def close(self) -> Any:
        self._maybe_fail()
        return None


def test_wrapper_passes_through_and_wraps() -> None:
    ok = _RedisKVClient(_FakeRedis(fail=False))  # type: ignore[arg-type]
    assert ok.get("k") == "value:k"
    ok.set("k", "v", ttl=5)
    ok.delete("k")
    assert ok.incr("k") == 3
    assert ok.expire("k", 5) is True
    assert ok.ttl("k") == 99
    assert ok.exists("k") is True
    assert ok.ping() is True
    ok.close()

    bad = _RedisKVClient(_FakeRedis(fail=True))  # type: ignore[arg-type]
    calls: list[Callable[[], Any]] = [
        lambda: bad.get("k"),
        lambda: bad.set("k", "v"),
        lambda: bad.delete("k"),
        lambda: bad.incr("k"),
        lambda: bad.expire("k", 1),
        lambda: bad.ttl("k"),
        lambda: bad.exists("k"),
        lambda: bad.ping(),
        lambda: bad.close(),
    ]
    for call in calls:
        with pytest.raises(KVUnavailableError, match="Redis 操作失败"):
            call()


def test_wrapper_reraises_non_redis_errors() -> None:
    """非 RedisError 异常原样上抛，不被吞掉。"""

    class Boom:
        def get(self, key: str) -> None:
            raise ValueError("not redis")

    boom_client = _RedisKVClient(Boom())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        boom_client.get("k")
