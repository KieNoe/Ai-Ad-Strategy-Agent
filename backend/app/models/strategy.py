import enum
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.task import Task


class StrategyStatus(str, enum.Enum):
    """策略生命周期状态（见开发指南 4.2：strategies.status 用枚举类型）。"""

    DRAFT = "draft"  # 已生成待用户确认
    CONFIRMED = "confirmed"  # 用户已确认
    EXECUTED = "executed"  # 已在模拟平台执行
    FAILED = "failed"  # 生成或执行失败


class Strategy(Base):
    """策略表 `strategies`：Agent 生成的结构化投放策略（ER：User → 多个 Strategy）。"""

    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    goal_text: Mapped[str] = mapped_column(Text)
    platform: Mapped[str] = mapped_column(String(20))
    budget: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    audience: Mapped[str] = mapped_column(String(255))
    raw_json: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[StrategyStatus] = mapped_column(
        Enum(StrategyStatus), default=StrategyStatus.DRAFT
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="strategies")
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="strategy",
        cascade="all, delete-orphan",
        order_by="Task.id",
    )
    execution_result: Mapped["ExecutionResult | None"] = relationship(
        back_populates="strategy",
        uselist=False,
        cascade="all, delete-orphan",
    )


# 避免循环引用：运行时再导入以解析 relationship 注解
from app.models.user import User  # noqa: E402,F401


class ExecutionResult(Base):
    """模拟投放结果表 `execution_results`（ER：Strategy → 一个 ExecutionResult）。"""

    __tablename__ = "execution_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("strategies.id"), unique=True, index=True
    )
    mock_campaign_id: Mapped[str] = mapped_column(String(64), unique=True)
    impressions: Mapped[int] = mapped_column(default=0)
    clicks: Mapped[int] = mapped_column(default=0)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), default="running")

    strategy: Mapped[Strategy] = relationship(back_populates="execution_result")
