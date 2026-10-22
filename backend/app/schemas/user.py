from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    """注册请求 DTO：密码为明文，仅在 API 层接收，落库前必须哈希。"""

    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=128)


class UserRead(BaseModel):
    """用户读取 DTO：绝不暴露 hashed_password。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    created_at: datetime
