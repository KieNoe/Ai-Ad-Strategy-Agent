"""认证接口：注册 / 登录（见开发指南 5.2）。"""

from fastapi import APIRouter, status
from sqlalchemy import select

from app.core import security
from app.core.exceptions import ConflictError, UnauthorizedError
from app.deps import CurrentUser, DbSession
from app.models import User
from app.schemas.auth import TokenResponse, UserLogin, UserRegister
from app.schemas.common import ApiResponse, ok
from app.schemas.user import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=ApiResponse[TokenResponse],
    status_code=status.HTTP_201_CREATED,
)
def register(body: UserRegister, db: DbSession) -> ApiResponse[TokenResponse]:
    """注册并直接签发 JWT（省去二次登录）。"""
    exists = db.scalar(select(User).where(User.username == body.username))
    if exists is not None:
        raise ConflictError("用户名已存在")
    user = User(
        username=body.username,
        hashed_password=security.hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return ok(_token_response(user))


@router.post("/login", response_model=ApiResponse[TokenResponse])
def login(body: UserLogin, db: DbSession) -> ApiResponse[TokenResponse]:
    """登录：用户名或密码错误统一返回 401（不提示具体哪项错误）。"""
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not security.verify_password(body.password, user.hashed_password):
        raise UnauthorizedError("用户名或密码错误")
    return ok(_token_response(user))


def _token_response(user: User) -> TokenResponse:
    """组装令牌响应：JWT + 脱敏用户信息。"""
    return TokenResponse(
        token=security.create_access_token(user.id),
        user=UserRead.model_validate(user),
    )
