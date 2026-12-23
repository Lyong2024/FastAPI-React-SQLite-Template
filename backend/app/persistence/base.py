"""持久化供应商组件 SPI（对应规划文档 §3.2）。

本模块只定义抽象契约与不可变配置结构，不引入任何驱动库；
SQLAlchemy 依赖仅限类型注解所在的 sql 子包使用。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session, sessionmaker


class PersistenceConfigurationError(RuntimeError):
    """持久化配置异常：URL 无法解析、Provider 缺失或冲突、驱动未安装等。"""


@dataclass(frozen=True, slots=True)
class PoolSettings:
    """统一连接池参数（env → PoolSettings，见 §3.4）。"""

    pool_size: int = 5
    max_overflow: int = 10
    pool_timeout: int = 30
    pool_recycle: int = 1800
    pool_pre_ping: bool = True
    pool_use_lifo: bool = False
    connect_timeout: int = 5


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    """Provider 能力声明：上层据此做兼容决策，不写散落的方言判断。"""

    name: str
    dialect: str
    schemes: tuple[str, ...]
    is_relational: bool = True
    supports_transactions: bool = True
    supports_savepoints: bool = True
    supports_returning: bool = True
    supports_json: bool = True
    requires_batch_ddl: bool = False
    async_capable: bool = False


@dataclass(frozen=True, slots=True)
class HealthStatus:
    """健康检查结果：探活是否成功、耗时与可选细节。"""

    healthy: bool
    latency_ms: float
    detail: str | None = None


class PersistenceProvider(ABC):
    """SQL 族持久化供应商 SPI。

    实现类负责「如何连接、如何池化、如何探活、如何迁移」；
    表结构定义（tables.py）与方言无关，由各 SQL Provider 共享。
    """

    name: ClassVar[str]

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """能力声明（注册表按 is_relational 区分 SQL/KV 用途亦依赖此项）。"""

    @classmethod
    @abstractmethod
    def accepts(cls, url: str) -> bool:
        """按 URL scheme/驱动判断该 Provider 是否认领此 URL。"""

    @abstractmethod
    def normalize_url(self, url: str) -> str:
        """规范化 URL（如 postgresql:// → postgresql+psycopg://）。"""

    @abstractmethod
    def create_engine(
        self,
        url: str,
        *,
        pool: PoolSettings,
        echo: bool,
        extra: Mapping[str, Any],
    ) -> Engine:
        """构建 SQLAlchemy Engine（池装配与驱动差异由实现处理）。"""

    def configure_engine_events(self, engine: Engine) -> None:  # noqa: B027
        """引擎事件钩子；默认空实现（可选钩子，非抽象契约），SQLite 挂 PRAGMA 监听。"""

    def create_session_factory(self, engine: Engine) -> sessionmaker[Session]:
        """会话工厂：autoflush 关闭、提交后不过期（§3.2 默认实现）。"""
        from sqlalchemy.orm import sessionmaker

        return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    @abstractmethod
    def health_check(self, engine: Engine) -> HealthStatus:
        """探活：执行 SELECT 1 并计时。"""

    def migration_render_as_batch(self) -> bool:
        """Alembic 迁移是否启用 batch 模式（= capabilities.requires_batch_ddl）。"""
        return self.capabilities.requires_batch_ddl

    def dispose(self, engine: Engine) -> None:
        """释放引擎连接池。"""
        engine.dispose()
