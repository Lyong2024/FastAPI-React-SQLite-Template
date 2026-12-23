"""缓存设施（规划文档 §6.4）。

基于 ``app.persistence.kv.base.KVClient`` 实现三类缓存：
令牌登出黑名单（denylist）、登录限流（rate limit）与 RBAC 权限缓存
（permission cache）。每个组件都可注入 ``enabled=False`` 或 ``KVUnavailableError``
时自动降级为"放行"，保证缓存故障不阻塞业务。
"""

from app.cache._common import warn_kv_degraded
from app.cache.denylist import TokenDenylist
from app.cache.permission_cache import PermissionCache
from app.cache.rate_limit import LoginRateLimiter

__all__ = [
    "TokenDenylist",
    "LoginRateLimiter",
    "PermissionCache",
    "warn_kv_degraded",
]
