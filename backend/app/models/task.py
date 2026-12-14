from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.strategy import Strategy


class Task(Base):
    """任务表 `tasks`：Agent 执行步骤/工具调用日志（ER：Strategy → 多个 Task）。

    每一步 Planning/Tool Use 的输入输出、耗时与状态均落库，
    供前端 SSE 结束后回看执行链，并支撑 Token/延迟统计（见开发指南 8.3）。
    """

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_id: Mapped[int] = mapped_column(ForeignKey("strategies.id"), index=True)
    step_name: Mapped[str] = mapped_column(String(50))
    tool_name: Mapped[str | None] = mapped_column(String(50))
    input_json: Mapped[dict | None] = mapped_column(JSON)
    output_json: Mapped[dict | None] = mapped_column(JSON)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    # LLM 调用的 token 用量（仅 llm_plan/llm_finalize 步骤有值，见 8.3）
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="success")

    strategy: Mapped["Strategy"] = relationship(back_populates="tasks")
