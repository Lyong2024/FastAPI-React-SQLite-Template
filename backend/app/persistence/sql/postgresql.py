"""PostgreSQL Provider（对应规划文档 §3.4 postgresql 行 / §3.3 别名表）。

`postgres://` / `postgresql://` 规范化为 `postgresql+psycopg://`（psycopg3）；
驱动未安装时在 create_engine 阶段抛启动期明确错误（提示 `uv sync --extra postgres`），
而不是运行期 ImportError。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from sqlalchemy.engine import make_url

from app.persistence.base import ProviderCapabilities
from app.persistence.registry import ProviderRegistry
from app.persistence.sql.provider import (
    SQLAlchemyProviderBase,
    require_driver,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy.engine import Engine

    from app.persistence.base import PoolSettings

_PG_DRIVERNAMES = frozenset({"postgres", "postgresql", "postgresql+psycopg"})


@ProviderRegistry.register
class PostgreSQLProvider(SQLAlchemyProviderBase):
    """PostgreSQL 持久化 Provider（psycopg3 驱动）。"""

    name: ClassVar[str] = "postgresql"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            dialect="postgresql",
            schemes=("postgres", "postgresql", "postgresql+psycopg"),
        )

    @classmethod
    def accepts(cls, url: str) -> bool:
        return make_url(url).drivername in _PG_DRIVERNAMES

    def normalize_url(self, url: str) -> str:
        parsed = make_url(url)
        if parsed.drivername in ("postgres", "postgresql"):
            return parsed.set(drivername="postgresql+psycopg").render_as_string(
                hide_password=False
            )
        return url

    def create_engine(
        self,
        url: str,
        *,
        pool: PoolSettings,
        echo: bool,
        extra: Mapping[str, Any],
    ) -> Engine:
        """QueuePool 全参数 + connect_timeout/application_name（§3.4）。"""
        require_driver("psycopg", "uv sync --extra postgres")
        connect_args: dict[str, Any] = {
            "connect_timeout": pool.connect_timeout,
            "application_name": "fastapi-rbac",
        }
        connect_args.update(extra)
        return super().create_engine(
            self.normalize_url(url), pool=pool, echo=echo, extra=connect_args
        )
