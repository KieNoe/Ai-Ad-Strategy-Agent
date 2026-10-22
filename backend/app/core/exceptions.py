"""业务异常体系：统一 `{code, data, msg}` 错误响应（见开发指南 5.1 错误码）。

`code` 与 HTTP 状态码保持一致：400 参数错误 / 401 未认证 / 404 不存在 /
409 冲突 / 429 限流 / 500 服务异常；由 `app.main` 的异常处理器转换为统一格式。
"""

from typing import Any


class AppError(Exception):
    """业务异常基类：携带 HTTP 状态码与面向用户的msg。"""

    http_status: int = 500
    code: int = 500

    def __init__(self, msg: str, data: Any = None) -> None:
        super().__init__(msg)
        self.msg = msg
        self.data = data


class BadRequestError(AppError):
    """400 参数错误（业务规则不满足，如重复执行）。"""

    http_status = 400
    code = 400


class UnauthorizedError(AppError):
    """401 未认证 / Token 无效。"""

    http_status = 401
    code = 401


class ForbiddenError(AppError):
    """403 无权限访问他人资源。"""

    http_status = 403
    code = 403


class NotFoundError(AppError):
    """404 资源不存在。"""

    http_status = 404
    code = 404


class ConflictError(AppError):
    """409 资源冲突（如用户名已存在）。"""

    http_status = 409
    code = 409


class RateLimitError(AppError):
    """429 触发限流。"""

    http_status = 429
    code = 429
