from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.strategy import Strategy


class User(Base):
    """用户表 `users`：注册用户及其历史策略（ER：User → 多个 Strategy）。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    strategies: Mapped[list["Strategy"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
