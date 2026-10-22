"""认证相关 DTO（见开发指南 5.2：注册/登录）。"""

from pydantic import BaseModel, Field

from app.schemas.user import UserRead


class UserRegister(BaseModel):
    """注册请求：密码上限 72 字节（bcrypt 限制，见 security.py）。"""

    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=72)


class UserLogin(BaseModel):
    """登录请求。"""

    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    """登录/注册响应：JWT 令牌（前端存 Zustand + localStorage，见 5.1）。"""

    token: str
    user: UserRead
