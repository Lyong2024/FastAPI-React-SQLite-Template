"""SqlAlchemyUnitOfWork 事务语义测试（T-3-11）。"""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.repositories.sql.uow import SqlAlchemyUnitOfWork
from app.repositories.sql.user_repo import SqlUserRepository
from tests.repositories.conftest import make_user


def test_commit_visible_in_other_session(
    session_factory: sessionmaker[Session],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)
    uow.users.add(make_user("alice@example.com"))
    uow.commit()
    with session_factory() as observer:
        assert SqlUserRepository(observer).get_by_email("alice@example.com") is not None
    uow.close()


def test_context_exception_rolls_back(
    session_factory: sessionmaker[Session],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)
    with pytest.raises(RuntimeError), uow:
        uow.users.add(make_user("bob@example.com"))
        raise RuntimeError("boom")
    with session_factory() as observer:
        assert SqlUserRepository(observer).get_by_email("bob@example.com") is None


def test_close_without_commit_rolls_back(
    session_factory: sessionmaker[Session],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)
    uow.users.add(make_user("carol@example.com"))
    uow.close()
    with session_factory() as observer:
        assert SqlUserRepository(observer).get_by_email("carol@example.com") is None


def test_enter_returns_self_and_lazy_repos(
    session_factory: sessionmaker[Session],
) -> None:
    uow = SqlAlchemyUnitOfWork(session_factory)
    with uow as entered:
        assert entered is uow
        assert entered.users is entered.users
    uow.close()
