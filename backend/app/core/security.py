"""安全工具：密码哈希（bcrypt）与 JWT 签发/解析。

所有密钥从 `app.config` 读取，绝不硬编码（见开发指南第 2 章约束 3）。
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import get_settings

settings = get_settings()

# bcrypt 仅使用前 72 字节，超长密码在此截断并记录（行为与 passlib 一致）
_BCRYPT_MAX_BYTES = 72


def hash_password(password: str) -> str:
    """将明文密码哈希为 bcrypt 字符串（含盐）。"""
    pwd_bytes = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """校验明文密码与 bcrypt 哈希是否匹配。"""
    pwd_bytes = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.checkpw(pwd_bytes, hashed.encode("utf-8"))


@dataclass(frozen=True)
class TokenPayload:
    """JWT 解析结果：`sub` 约定为用户 id。"""

    user_id: int


def create_access_token(user_id: int) -> str:
    """签发 JWT（HS256），过期时间取自配置 `JWT_EXPIRE_MINUTES`。"""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_expire_minutes
    )
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> TokenPayload:
    """解析并校验 JWT；无效或过期时抛出 `jwt.PyJWTError` 由调用方转换。"""
    payload = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    return TokenPayload(user_id=int(payload["sub"]))
