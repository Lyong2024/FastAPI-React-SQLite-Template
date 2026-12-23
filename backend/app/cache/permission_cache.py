"""RBAC 权限缓存（规划文档 §6.4）。

缓存用户的角色/权限码/数据范围快照，并以全局 epoch 计数器实现
"任何 RBAC 变更后整体失效"：``bump_epoch`` 递增全局 epoch 后，
所有旧 epoch 的缓存条目因 epoch 不匹配而自然失效。
KV 不可用时降级为未命中（回源数据库）。
"""

import json
from logging import getLogger
from typing import Any

from app.cache._common import warn_kv_degraded
from app.persistence.kv.base import KVClient, KVUnavailableError

logger = getLogger(__name__)

_EPOCH_KEY = "rbac:epoch"
_USER_ACCESS_PREFIX = "rbac:u:"
_USER_ACCESS_SUFFIX = ":access"


class PermissionCache:
    """用户权限快照缓存。

    ``enabled=False`` 时全部操作为 no-op（读返回 None），
    调用方据此回源数据库。
    """

    def __init__(
        self, kv: KVClient, *, enabled: bool = True, ttl_seconds: int = 300
    ) -> None:
        self._kv = kv
        self._enabled = enabled
        self._ttl_seconds = ttl_seconds

    def _user_key(self, user_id: str) -> str:
        return f"{_USER_ACCESS_PREFIX}{user_id}{_USER_ACCESS_SUFFIX}"

    def get_epoch(self) -> int:
        """读取全局 epoch；KV 不可用时返回 0（所有缓存视为失效）。"""
        if not self._enabled:
            return 0
        try:
            raw = self._kv.get(_EPOCH_KEY)
            return int(raw) if raw is not None else 0
        except (KVUnavailableError, ValueError) as exc:
            warn_kv_degraded("PermissionCache.get_epoch", exc)
            return 0

    def bump_epoch(self) -> None:
        """RBAC 变更后递增全局 epoch，使所有缓存条目失效。"""
        if not self._enabled:
            return
        try:
            self._kv.incr(_EPOCH_KEY)
        except KVUnavailableError as exc:
            warn_kv_degraded("PermissionCache.bump_epoch", exc)

    def get(self, user_id: str, epoch: int) -> dict[str, Any] | None:
        """读取用户缓存快照；epoch 不匹配、未命中或 KV 不可用返回 None。"""
        if not self._enabled:
            return None
        try:
            raw = self._kv.get(self._user_key(user_id))
            if raw is None:
                return None
            payload: dict[str, Any] = json.loads(raw)
            if payload.get("epoch") != epoch:
                return None
            return payload
        except (KVUnavailableError, ValueError, json.JSONDecodeError) as exc:
            warn_kv_degraded("PermissionCache.get", exc)
            return None

    def set(self, user_id: str, epoch: int, payload: dict[str, Any]) -> None:
        """写入用户缓存快照（附带当前 epoch 与 TTL）。"""
        if not self._enabled:
            return
        try:
            self._kv.set(
                self._user_key(user_id),
                json.dumps({"epoch": epoch, **payload}),
                ttl=self._ttl_seconds,
            )
        except (KVUnavailableError, TypeError) as exc:
            warn_kv_degraded("PermissionCache.set", exc)

    def invalidate_user(self, user_id: str) -> None:
        """删除单个用户的缓存条目。"""
        if not self._enabled:
            return
        try:
            self._kv.delete(self._user_key(user_id))
        except KVUnavailableError as exc:
            warn_kv_degraded("PermissionCache.invalidate_user", exc)
