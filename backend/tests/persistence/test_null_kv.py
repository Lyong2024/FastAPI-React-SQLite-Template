"""NullKV Provider 降级行为（§3.4 null 行）。"""

from __future__ import annotations

from app.persistence.config import KVPoolSettings
from app.persistence.kv.base import KVClient
from app.persistence.kv.null import NullKVClient, NullKVProvider


def test_null_client_noop_values() -> None:
    client = NullKVClient()
    assert client.get("k") is None
    client.set("k", "v")
    client.set("k", "v", ttl=10)
    client.delete("k")
    assert client.incr("k") is None
    assert client.expire("k", 10) is False
    assert client.ttl("k") == -2
    assert client.exists("k") is False
    assert client.ping() is False
    client.close()
    assert isinstance(client, KVClient)


def test_null_provider() -> None:
    provider = NullKVProvider()
    assert provider.name == "null"
    client = provider.create_client("", pool=KVPoolSettings(url=""))
    assert isinstance(client, NullKVClient)
