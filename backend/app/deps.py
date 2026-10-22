"""FastAPI 依赖注入：数据库会话与当前登录用户（见开发指南 1.4 deps.py）。"""

from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.core import security
from app.core.exceptions import UnauthorizedError
from app.models import User

settings = get_settings()

# 同步引擎（endpoints 以同步 def 编写，由 FastAPI 线程池调度）
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # 断线自动重连（MySQL wait_timeout 场景）
    pool_recycle=3600,
)
SessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)


def get_db() -> Generator[Session, None, None]:
    """请求级数据库会话：结束时关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# auto_error=False：自行抛出统一格式的 401，而非 FastAPI 默认格式
bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_current_user(
    credentials: Credentials,
    db: DbSession,
) -> User:
    """从 `Authorization: Bearer <token>` 解析当前用户；无效则 401。"""
    if credentials is None:
        raise UnauthorizedError("未认证：缺少 Authorization 头")
    try:
        payload = security.decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Token 无效或已过期") from exc
    user = db.get(User, payload.user_id)
    if user is None:
        raise UnauthorizedError("用户不存在")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
