"""登录限流（规划文档 §6.4）。

按 ``ip:username`` 维度计数失败登录次数，窗口内达到上限即限流；
登录成功后调用 ``reset`` 清零计数。KV 不可用时降级为放行
（``is_limited`` 返回 False）。
"""

from logging import getLogger

from app.cache._common import warn_kv_degraded
from app.persistence.kv.base import KVClient, KVUnavailableError

logger = getLogger(__name__)

_RATE_LIMIT_PREFIX = "ratelimit:login:"


class LoginRateLimiter:
    """登录失败次数限流器。

    ``max_attempts`` 为窗口内允许的最大失败次数，
    ``window_seconds`` 为计数窗口长度。``enabled=False`` 时不限流。
    """

    def __init__(
        self,
        kv: KVClient,
        *,
        enabled: bool = True,
        max_attempts: int,
        window_seconds: int,
    ) -> None:
        self._kv = kv
        self._enabled = enabled
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds

    def _key(self, ip: str, username: str) -> str:
        return f"{_RATE_LIMIT_PREFIX}{ip}:{username}"

    def is_limited(self, ip: str, username: str) -> bool:
        """判断是否已达上限；KV 不可用时降级为 False（放行）。"""
        if not self._enabled:
            return False
        try:
            count = self._kv.get(self._key(ip, username))
            return count is not None and int(count) >= self._max_attempts
        except (KVUnavailableError, ValueError) as exc:
            warn_kv_degraded("LoginRateLimiter.is_limited", exc)
            return False

    def record_failure(self, ip: str, username: str) -> int:
        """失败一次计数 +1；首次计数时设置窗口过期，返回当前计数。"""
        if not self._enabled:
            return 0
        key = self._key(ip, username)
        try:
            count = self._kv.incr(key)
            if count == 1:
                self._kv.expire(key, self._window_seconds)
            return count if count is not None else 0
        except KVUnavailableError as exc:
            warn_kv_degraded("LoginRateLimiter.record_failure", exc)
            return 0

    def reset(self, ip: str, username: str) -> None:
        """登录成功后清零计数。"""
        if not self._enabled:
            return
        try:
            self._kv.delete(self._key(ip, username))
        except KVUnavailableError as exc:
            warn_kv_degraded("LoginRateLimiter.reset", exc)
