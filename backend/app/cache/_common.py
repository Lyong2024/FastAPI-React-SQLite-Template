"""缓存模块共享工具：KV 不可用时的限速告警。"""

import logging
import time
from typing import Final

logger = logging.getLogger(__name__)

_KV_DEGRADE_WARN_INTERVAL_SECONDS: Final[float] = 60.0
_last_warn_at: float = 0.0


def warn_kv_degraded(component: str, exc: BaseException) -> None:
    """记录 KV 不可用告警；同一组件 60 秒内只告警一次，避免刷屏。"""
    global _last_warn_at
    now = time.monotonic()
    if now - _last_warn_at < _KV_DEGRADE_WARN_INTERVAL_SECONDS:
        return
    _last_warn_at = now
    logger.warning("KV unavailable for %s, degrading to no-op: %s", component, exc)
