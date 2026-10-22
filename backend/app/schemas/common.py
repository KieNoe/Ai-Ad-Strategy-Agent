"""统一响应格式 DTO：`{ "code": 0, "data": ..., "msg": "ok" }`（见开发指南 5.1）。"""

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应包装：成功 `code=0`，失败 `code` 为 HTTP 状态码。"""

    code: int = 0
    data: T | None = None
    msg: str = "ok"


def ok(data: T) -> ApiResponse[T]:
    """构造成功响应。"""
    return ApiResponse(data=data)


def err(msg: str, code: int, data: object = None) -> ApiResponse[None]:
    """构造失败响应。"""
    return ApiResponse(code=code, data=data, msg=msg)
