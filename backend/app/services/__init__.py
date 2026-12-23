"""应用服务层（规划文档 §6.3）。

六个服务模块：``access_service``（RBAC 聚合）、``auth_service``（认证/令牌）、
``user_service``（用户）、``item_service``（条目）、``role_service``（角色）、
``permission_service``（权限目录）、``department_service``（部门）。
服务层面向 ``app.repositories.ports`` 编程，写操作内部 ``uow.commit()``，
业务错误统一 raise ``app.core.exceptions`` 子类。
"""
