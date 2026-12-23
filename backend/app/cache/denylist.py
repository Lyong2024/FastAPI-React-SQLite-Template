"""令牌登出黑名单（规划文档 §6.4）。

以 ``jti`` 为键写入 KV 并设置与令牌剩余有效期相同的 TTL，
使已登出的令牌在 ``is_revoked`` 检查中命中黑名单而被拒绝。
KV 不可用时降级为放行（返回未撤销）。
"""

from logging import getLogger

from app.cache._common import warn_kv_degraded
from app.persistence.kv.base import KVClient, KVUnavailableError

logger = getLogger(__name__)

_JTI_PREFIX = "auth:denylist:jti:"


class TokenDenylist:
    """令牌登出黑名单。

    ``enabled=False`` 时所有操作为 no-op（不写入、永不撤销），
    用于部署上显式关闭撤销能力而不改动调用方代码。
    """

    def __init__(self, kv: KVClient, *, enabled: bool = True) -> None:
        self._kv = kv
        self._enabled = enabled

    def add(self, jti: str, ttl_seconds: int) -> None:
        """将 ``jti`` 加入黑名单，TTL 到期后自动清除。"""
        if not self._enabled or ttl_seconds <= 0:
            return
        try:
            self._kv.set(_JTI_PREFIX + jti, "1", ttl=ttl_seconds)
        except KVUnavailableError as exc:
            warn_kv_degraded("TokenDenylist.add", exc)

    def is_revoked(self, jti: str) -> bool:
        """判断 ``jti`` 是否已被撤销；KV 不可用时降级为 False（放行）。"""
        if not self._enabled:
            return False
        try:
            return self._kv.exists(_JTI_PREFIX + jti)
        except KVUnavailableError as exc:
            warn_kv_degraded("TokenDenylist.is_revoked", exc)
            return False
