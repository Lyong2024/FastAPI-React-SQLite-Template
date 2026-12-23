"""MySQL Provider（对应规划文档 §3.4 mysql 行 / §3.3 别名表）。

`mysql://` / `mariadb://` 规范化为 `mysql+pymysql://`；
charset 固定 utf8mb4（§4.2 字符串长度按 utf8mb4 索引上限设计）；
驱动未安装时抛启动期明确错误（提示 `uv sync --extra mysql`）。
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

_MYSQL_DRIVERNAMES = frozenset({"mysql", "mysql+pymysql", "mariadb", "mariadb+pymysql"})


@ProviderRegistry.register
class MySQLProvider(SQLAlchemyProviderBase):
    """MySQL/MariaDB 持久化 Provider（PyMySQL 驱动）。"""

    name: ClassVar[str] = "mysql"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            dialect="mysql",
            schemes=("mysql", "mysql+pymysql", "mariadb", "mariadb+pymysql"),
        )

    @classmethod
    def accepts(cls, url: str) -> bool:
        return make_url(url).drivername in _MYSQL_DRIVERNAMES

    def normalize_url(self, url: str) -> str:
        parsed = make_url(url)
        if parsed.drivername in ("mysql", "mariadb"):
            return parsed.set(drivername="mysql+pymysql").render_as_string(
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
        """QueuePool 全参数 + charset/connect_timeout（§3.4）。"""
        require_driver("pymysql", "uv sync --extra mysql")
        connect_args: dict[str, Any] = {
            "charset": "utf8mb4",
            "connect_timeout": pool.connect_timeout,
        }
        connect_args.update(extra)
        return super().create_engine(
            self.normalize_url(url), pool=pool, echo=echo, extra=connect_args
        )
