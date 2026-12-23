"""应用层业务异常类型（规划文档 §6.3）。

服务层（``app/services/**``）统一 raise 这些异常携带业务错误文案；
``app/main.py`` 注册全局异常处理器，将 ``AppError`` 子类映射为
``{"detail": str}`` 响应并采用对应状态码。路由层不再手写重复校验，
也不直接构造这些异常之外的 HTTPException。
"""

from typing import ClassVar


class AppError(Exception):
    """业务异常基类：携带错误文案 ``detail``。

    ``status_code`` 为类级常量，决定全局异常处理器返回的 HTTP 状态码；
    实例化时只需提供 ``detail``（与模板旧路由 ``HTTPException(detail=...)``
    的文案逐字一致，见规划文档 §8.1）。
    """

    status_code: ClassVar[int] = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail

    def __str__(self) -> str:
        return self.detail


class NotFoundError(AppError):
    """资源不存在（404），如 ``User not found`` / ``Item not found`` / ``Role not found``。"""

    status_code: ClassVar[int] = 404


class ConflictError(AppError):
    """唯一性/引用冲突（409），如 ``Role code already exists`` / ``Department has users``。"""

    status_code: ClassVar[int] = 409


class ForbiddenError(AppError):
    """权限不足（403），如 ``Not enough permissions``。"""

    status_code: ClassVar[int] = 403


class RuleViolationError(AppError):
    """业务规则/校验失败（400），如 ``System roles cannot be deleted``。"""

    status_code: ClassVar[int] = 400


class TooManyRequestsError(AppError):
    """登录限流超限（429），detail 为 ``Too many login attempts, please try again later``。"""

    status_code: ClassVar[int] = 429


class PasswordTooShortError(AppError):
    """密码长度不足（422），与 pydantic ``min_length=8`` 语义保持一致。"""

    status_code: ClassVar[int] = 422
