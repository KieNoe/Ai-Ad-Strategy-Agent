"""Agent 结构化输出模型（开发指南 1.4 core/schemas.py / 7.4 StrategySchema）。

这里定义两层契约：
1. `PlanSchema`：Planning 阶段 LLM 输出的执行计划（工具选择）。
2. `StrategySchema`：Finalize 阶段 LLM 输出的最终策略 JSON，
   也是 Guardrails 校验的目标模型（第 8 章失败率攻坚即围绕它）。
金额字段用 float（JSON 数值契约，与前端 types.ts 的 StrategyJson 对齐）；
数据库落库的 Decimal 转换在 API 层完成。
"""

from typing import Literal

from pydantic import BaseModel, Field

# 与前端 types.ts / 5.3 JSON Schema 保持一致
Platform = Literal["douyin", "wechat", "weibo", "xiaohongshu"]
Goal = Literal["awareness", "conversion", "traffic"]


# ---------- Planning 阶段 ----------


class PlanStep(BaseModel):
    """计划中的单步：选择哪个工具、传什么参数、为什么。"""

    tool: str = Field(description="工具名，必须是可用工具之一")
    args: dict = Field(default_factory=dict, description="工具入参")
    reason: str = Field(default="", description="选择该工具的理由")


class PlanSchema(BaseModel):
    """Planning 输出：有序的执行步骤列表。"""

    steps: list[PlanStep] = Field(default_factory=list, max_length=10)


# ---------- Finalize 阶段 ----------


class AdCopy(BaseModel):
    """广告创意文案（标题 + 正文 + CTA）。"""

    title: str = Field(max_length=30)
    body: str = Field(max_length=120)
    cta: str = Field(max_length=10)


class BudgetPhase(BaseModel):
    """预算分配阶段。"""

    name: str = Field(max_length=20)
    days: int = Field(ge=0)
    budget_ratio: float = Field(ge=0, le=1)
    budget: float = Field(ge=0)


class BidSuggestion(BaseModel):
    """出价建议。"""

    mode: str = Field(max_length=20)
    suggested_bid: float = Field(ge=0)


class PerformanceEstimate(BaseModel):
    """投放效果预估。"""

    impressions_est: int = Field(ge=0)
    ctr_est: float = Field(ge=0, le=1)
    cpc_est: float = Field(ge=0)


class StrategySchema(BaseModel):
    """最终投放策略（Guardrails 校验目标，对应 7.4 的 StrategySchema）。"""

    platform: Platform
    budget: float = Field(ge=100)
    duration_days: int = Field(ge=1, le=90)
    audience: str = Field(max_length=255)
    goal: Goal
    constraints: str | None = None
    daily_budget: float = Field(ge=0)
    phases: list[BudgetPhase] = Field(min_length=1)
    ad_copies: list[AdCopy] = Field(min_length=1)
    bid_suggestion: BidSuggestion
    performance_estimate: PerformanceEstimate
    policy_references: list[str] = Field(
        default_factory=list,
        description="引用的政策来源（第 9 章 RAG 接入后填充）",
    )
