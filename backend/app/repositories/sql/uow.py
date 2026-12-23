"""`UnitOfWork` 协议的 SQLAlchemy 实现（§3.6 请求级工作单元）。

仓储惰性构建（首次访问属性时才创建 Session 与对应 Repository）；
上下文管理器语义：异常退出回滚、正常退出不自动提交（调用方显式
`commit()`），退出时始终 `close()`——SQLAlchemy 2.x 的 `Session.close()`
自身会回滚未提交事务，因此未 commit 的更改在 close 后必然不可见。
"""

from __future__ import annotations

from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session, sessionmaker

from app.repositories.sql.department_repo import SqlDepartmentRepository
from app.repositories.sql.item_repo import SqlItemRepository
from app.repositories.sql.permission_repo import SqlPermissionRepository
from app.repositories.sql.role_repo import SqlRoleRepository
from app.repositories.sql.user_repo import SqlUserRepository


class SqlAlchemyUnitOfWork:
    """单 Session 工作单元：聚合五个仓储，异常回滚、显式提交。"""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._users: SqlUserRepository | None = None
        self._roles: SqlRoleRepository | None = None
        self._permissions: SqlPermissionRepository | None = None
        self._departments: SqlDepartmentRepository | None = None
        self._items: SqlItemRepository | None = None

    @property
    def session(self) -> Session:
        """当前 Session（首次访问时惰性创建）。"""
        if self._session is None:
            self._session = self._session_factory()
        return self._session

    @property
    def users(self) -> SqlUserRepository:
        if self._users is None:
            self._users = SqlUserRepository(self.session)
        return self._users

    @property
    def roles(self) -> SqlRoleRepository:
        if self._roles is None:
            self._roles = SqlRoleRepository(self.session)
        return self._roles

    @property
    def permissions(self) -> SqlPermissionRepository:
        if self._permissions is None:
            self._permissions = SqlPermissionRepository(self.session)
        return self._permissions

    @property
    def departments(self) -> SqlDepartmentRepository:
        if self._departments is None:
            self._departments = SqlDepartmentRepository(self.session)
        return self._departments

    @property
    def items(self) -> SqlItemRepository:
        if self._items is None:
            self._items = SqlItemRepository(self.session)
        return self._items

    def commit(self) -> None:
        if self._session is not None:
            self._session.commit()

    def rollback(self) -> None:
        if self._session is not None:
            self._session.rollback()

    def flush(self) -> None:
        if self._session is not None:
            self._session.flush()

    def close(self) -> None:
        if self._session is not None:
            # SQLAlchemy 2.x：close() 本身回滚未提交事务并归还连接。
            self._session.close()
            self._session = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            self.rollback()
        self.close()
