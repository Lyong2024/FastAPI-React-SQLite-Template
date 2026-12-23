"""SQLAlchemy Provider 基类（对应规划文档 §3.2 / §3.4）。

统一实现：QueuePool 全参数装配、会话工厂、SELECT 1 探活计时、
batch 迁移钩子与 dispose；子类只需覆盖 URL 规范化、connect_args
与（必要时）池类型差异。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from app.persistence.base import (
    HealthStatus,
    PersistenceConfigurationError,
    PersistenceProvider,
    PoolSettings,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy.engine import Engine


class SQLAlchemyProviderBase(PersistenceProvider):
    """SQL 族 Provider 通用骨架（池化/会话/探活/迁移钩子）。"""

    def create_engine(
        self,
        url: str,
        *,
        pool: PoolSettings,
        echo: bool,
        extra: Mapping[str, Any],
    ) -> Engine:
        """QueuePool 全参数装配；`extra` 作为驱动 connect_args 传入。"""
        from sqlalchemy import create_engine

        return create_engine(
            url,
            echo=echo,
            poolclass=QueuePool,
            pool_size=pool.pool_size,
            max_overflow=pool.max_overflow,
            pool_timeout=pool.pool_timeout,
            pool_recycle=pool.pool_recycle,
            pool_pre_ping=pool.pool_pre_ping,
            pool_use_lifo=pool.pool_use_lifo,
            connect_args=dict(extra),
        )

    def health_check(self, engine: Engine) -> HealthStatus:
        """执行 `SELECT 1` 并计时；失败返回 healthy=False 与异常摘要。"""
        start = time.perf_counter()
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            latency_ms = (time.perf_counter() - start) * 1000
            return HealthStatus(healthy=True, latency_ms=round(latency_ms, 3))
        except Exception as exc:  # noqa: BLE001 - 探活失败统一降级为不健康
            latency_ms = (time.perf_counter() - start) * 1000
            return HealthStatus(
                healthy=False,
                latency_ms=round(latency_ms, 3),
                detail=str(exc)[:200],
            )


def require_driver(module_name: str, extra_hint: str) -> None:
    """驱动缺失时抛启动期明确错误（不做运行期 ImportError）。"""
    import importlib.util

    if importlib.util.find_spec(module_name) is None:
        raise PersistenceConfigurationError(
            f"缺少 {module_name} 驱动；请先安装: {extra_hint}"
        )
