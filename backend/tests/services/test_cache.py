"""缓存设施单测：denylist / 限流 / 权限缓存（Fake 与 Broken KV）。"""

import logging
from types import SimpleNamespace

import pytest

from app.cache import _common
from app.cache.denylist import TokenDenylist
from app.cache.permission_cache import PermissionCache
from app.cache.rate_limit import LoginRateLimiter
from app.persistence.kv.base import KVUnavailableError
from tests.services.conftest import BrokenKVClient, FakeKVClient


@pytest.fixture(autouse=True)
def reset_warn_state() -> None:
    """每个用例重置限速告警全局状态，避免跨用例串扰。"""
    _common._last_warn_at = 0.0


class TestTokenDenylist:
    def test_add_then_is_revoked(
        self, denylist: TokenDenylist, kv: FakeKVClient
    ) -> None:
        denylist.add("jti-1", 3600)
        assert denylist.is_revoked("jti-1")
        assert not denylist.is_revoked("jti-2")
        assert kv.exists("auth:denylist:jti:jti-1")

    def test_add_nonpositive_ttl_noop(self, kv: FakeKVClient) -> None:
        denylist = TokenDenylist(kv)
        denylist.add("jti-1", 0)
        denylist.add("jti-2", -5)
        assert not kv.exists("auth:denylist:jti:jti-1")
        assert not kv.exists("auth:denylist:jti:jti-2")
        assert not denylist.is_revoked("jti-1")

    def test_disabled_noop(self, kv: FakeKVClient) -> None:
        denylist = TokenDenylist(kv, enabled=False)
        denylist.add("jti-1", 3600)
        assert not kv.exists("auth:denylist:jti:jti-1")
        assert not denylist.is_revoked("jti-1")

    def test_broken_kv_degrades(self) -> None:
        denylist = TokenDenylist(BrokenKVClient())
        denylist.add("jti-1", 3600)  # 不抛出
        assert not denylist.is_revoked("jti-1")


class TestLoginRateLimiter:
    def test_records_and_limits(self, rate_limiter: LoginRateLimiter) -> None:
        assert not rate_limiter.is_limited("1.2.3.4", "u@example.com")
        rate_limiter.record_failure("1.2.3.4", "u@example.com")
        rate_limiter.record_failure("1.2.3.4", "u@example.com")
        assert not rate_limiter.is_limited("1.2.3.4", "u@example.com")
        rate_limiter.record_failure("1.2.3.4", "u@example.com")
        assert rate_limiter.is_limited("1.2.3.4", "u@example.com")

    def test_reset_clears(self, rate_limiter: LoginRateLimiter) -> None:
        for _ in range(3):
            rate_limiter.record_failure("1.2.3.4", "u@example.com")
        assert rate_limiter.is_limited("1.2.3.4", "u@example.com")
        rate_limiter.reset("1.2.3.4", "u@example.com")
        assert not rate_limiter.is_limited("1.2.3.4", "u@example.com")

    def test_separate_keys(self, rate_limiter: LoginRateLimiter) -> None:
        for _ in range(3):
            rate_limiter.record_failure("1.1.1.1", "a@x.com")
        assert rate_limiter.is_limited("1.1.1.1", "a@x.com")
        assert not rate_limiter.is_limited("2.2.2.2", "a@x.com")
        assert not rate_limiter.is_limited("1.1.1.1", "b@x.com")

    def test_disabled_never_limits(self, kv: FakeKVClient) -> None:
        limiter = LoginRateLimiter(kv, enabled=False, max_attempts=1, window_seconds=60)
        limiter.record_failure("1.2.3.4", "u@x.com")
        assert not limiter.is_limited("1.2.3.4", "u@x.com")

    def test_broken_kv_passes(self) -> None:
        limiter = LoginRateLimiter(
            BrokenKVClient(), enabled=True, max_attempts=1, window_seconds=60
        )
        assert not limiter.is_limited("1.2.3.4", "u@x.com")
        limiter.record_failure("1.2.3.4", "u@x.com")  # 不抛出


class TestPermissionCache:
    def test_set_then_get(self, permission_cache: PermissionCache) -> None:
        epoch = permission_cache.get_epoch()
        permission_cache.set(
            "u-1", epoch, {"roles": ["user"], "permissions": ["item:read"]}
        )
        cached = permission_cache.get("u-1", epoch)
        assert cached is not None
        assert cached["roles"] == ["user"]
        assert cached["epoch"] == epoch

    def test_epoch_mismatch_misses(self, permission_cache: PermissionCache) -> None:
        permission_cache.set("u-1", 5, {"roles": []})
        assert permission_cache.get("u-1", 6) is None
        assert permission_cache.get("u-1", 5) is not None

    def test_bump_epoch_invalidates(self, permission_cache: PermissionCache) -> None:
        permission_cache.set("u-1", permission_cache.get_epoch(), {"roles": []})
        permission_cache.bump_epoch()
        assert permission_cache.get("u-1", permission_cache.get_epoch()) is None
        assert permission_cache.get_epoch() >= 1

    def test_invalidate_user(self, permission_cache: PermissionCache) -> None:
        epoch = permission_cache.get_epoch()
        permission_cache.set("u-1", epoch, {"roles": []})
        permission_cache.invalidate_user("u-1")
        assert permission_cache.get("u-1", epoch) is None

    def test_disabled_noop(self, kv: FakeKVClient) -> None:
        cache = PermissionCache(kv, enabled=False)
        cache.set("u-1", 1, {"roles": []})
        assert cache.get("u-1", 1) is None
        assert cache.get_epoch() == 0
        cache.bump_epoch()
        assert not kv.exists("rbac:epoch")

    def test_broken_kv_degrades(self) -> None:
        cache = PermissionCache(BrokenKVClient(), enabled=True)
        assert cache.get_epoch() == 0
        cache.set("u-1", 0, {"roles": []})  # 不抛出
        assert cache.get("u-1", 0) is None
        cache.bump_epoch()  # 不抛出

    def test_degraded_warning_is_rate_limited(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        cache = PermissionCache(BrokenKVClient(), enabled=True)
        with caplog.at_level(logging.WARNING, logger="app.cache._common"):
            cache.get_epoch()
            cache.get_epoch()
        warnings = [
            record for record in caplog.records if record.name == "app.cache._common"
        ]
        assert len(warnings) == 1


class TestWarnKvDegraded:
    def test_logs_once_per_interval(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        clock = [1000.0]
        monkeypatch.setattr(
            _common, "time", SimpleNamespace(monotonic=lambda: clock[0])
        )
        with caplog.at_level(logging.WARNING, logger="app.cache._common"):
            _common.warn_kv_degraded("Comp", KVUnavailableError("e"))
            clock[0] = 1001.0
            _common.warn_kv_degraded("Comp", KVUnavailableError("e"))  # 限速
            clock[0] = 1061.0
            _common.warn_kv_degraded("Comp", KVUnavailableError("e"))  # 新窗口
        records = [r for r in caplog.records if r.name == "app.cache._common"]
        assert len(records) == 2
