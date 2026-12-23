"""SQLAlchemy 2.x 仓储实现（§3.6；对应 `app.repositories.ports` 协议）。

模块布局：`mappers.py`（ORM↔领域实体纯函数映射）+ 五个 `Sql*Repository`
+ `SqlAlchemyUnitOfWork`（由 `PersistenceRuntime.create_uow()` 延迟导入）。
所有写操作仅 `flush()`，事务提交由 UoW / seed 入口负责。
"""
