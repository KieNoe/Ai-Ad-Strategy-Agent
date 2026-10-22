from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.strategy import StrategyStatus
from app.schemas.execution_result import ExecutionResultRead
from app.schemas.task import TaskRead

# 投放平台枚举（与前端 types.ts、开发指南 5.3 JSON Schema 保持一致）
Platform = Literal["douyin", "wechat", "weibo", "xiaohongshu"]

# 营销目标枚举（5.3）
Goal = Literal["awareness", "conversion", "traffic"]


class GenerateRequest(BaseModel):
    """策略生成请求（SSE 流式接口入参，JSON Schema 见开发指南 5.3）。

    注意：`duration_days` 不落 `strategies` 表（4.2 未定义该列），
    随请求进入 Agent 上下文并包含在最终 `raw_json` 中。
    """

    platform: Platform
    budget: Decimal = Field(ge=100)
    duration_days: int = Field(ge=1, le=90)
    audience: str = Field(min_length=1, max_length=255)
    goal: Goal
    constraints: str | None = Field(default=None, max_length=500)


class StrategyCreate(BaseModel):
    """策略创建 DTO：持久化 Agent 生成结果时使用；user_id 来自认证上下文。"""

    goal_text: str = Field(min_length=1)
    platform: Platform
    budget: Decimal = Field(gt=0)
    audience: str = Field(min_length=1)


class StrategyRead(BaseModel):
    """策略读取 DTO：列表/详情共用字段（注意 budget 上限等输入校验在 GenerateRequest，见第 5 章）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    goal_text: str
    platform: str
    budget: Decimal
    audience: str
    raw_json: dict | None = None
    status: StrategyStatus
    created_at: datetime


class StrategyDetail(StrategyRead):
    """策略详情 DTO：含任务链（Agent 步骤日志）与模拟投放结果。"""

    tasks: list[TaskRead] = Field(default_factory=list)
    execution_result: ExecutionResultRead | None = None
