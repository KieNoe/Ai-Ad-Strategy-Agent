"""Agent 主循环入口（占位实现）。

> ⚠️ 当前为**规则模板占位版**：不调用 LLM，用于先跑通第 5 章 SSE 契约与
> 第 2 章里程碑验收。第 7 章将按开发指南 7.1/7.4 替换为
> DeepSeek 封装 + Planning/Tool Use 循环 + Guardrails 的真实实现，
> 本文件的 `run()` 签名与事件协议保持不变（先契约后实现，见 12.1）。

事件协议（供 `app.api.strategy` 消费）：
- `("log", {"message": str})`                思考过程日志
- `("task", {step_name, tool_name, input, output, latency_ms})`  工具调用记录
- `("result", {"strategy": dict})`           最终结构化策略 JSON
"""

import asyncio
import time
from collections.abc import AsyncGenerator
from decimal import Decimal
from typing import Literal

from app.schemas.strategy import GenerateRequest

EventType = Literal["log", "task", "result"]


async def run(request: GenerateRequest) -> AsyncGenerator[tuple[EventType, dict], None]:
    """执行策略生成流程，以 SSE 事件流形式产出过程与最终结果。"""
    yield "log", {"message": f"解析投放目标：{request.platform} / {request.goal}"}

    # [1] 查询平台政策（占位：第 7 章接入 RAG 检索）
    started = time.perf_counter()
    await asyncio.sleep(0.05)
    yield "task", {
        "step_name": "query_platform_policy",
        "tool_name": "query_platform_policy",
        "input": {"platform": request.platform},
        "output": {"summary": f"{request.platform} 投放政策摘要（占位）"},
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }

    # [2] 预算拆分
    started = time.perf_counter()
    await asyncio.sleep(0.05)
    daily_budget = (Decimal(request.budget) / request.duration_days).quantize(
        Decimal("0.01")
    )
    yield "task", {
        "step_name": "calculate_budget_split",
        "tool_name": "calculate_budget_split",
        "input": {
            "budget": str(request.budget),
            "duration_days": request.duration_days,
        },
        "output": {"daily_budget": str(daily_budget)},
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }

    # [3] 创意文案（占位模板）
    started = time.perf_counter()
    await asyncio.sleep(0.05)
    copies = [
        {
            "title": f"限时福利 | {request.audience}专属优惠",
            "body": f"专为{request.audience}打造的{request.goal}解决方案，立即了解。",
            "cta": "立即抢购",
        },
        {
            "title": "口碑之选，错过再等一年",
            "body": "千万用户信赖，品质保障，现在下单享额外礼遇。",
            "cta": "查看详情",
        },
        {
            "title": "新人专享首单立减",
            "body": f"针对{request.audience}的定制化推荐，抢先体验。",
            "cta": "领取优惠",
        },
    ]
    yield "task", {
        "step_name": "generate_ad_copy",
        "tool_name": "generate_ad_copy",
        "input": {"audience": request.audience, "platform": request.platform},
        "output": {"copies_count": len(copies)},
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }

    # [4] 效果预估（占位公式）
    started = time.perf_counter()
    await asyncio.sleep(0.05)
    impressions_est = int(request.budget * 10)  # CPM=100 元
    ctr_est = 0.02
    yield "task", {
        "step_name": "estimate_performance",
        "tool_name": "estimate_performance",
        "input": {"budget": str(request.budget), "platform": request.platform},
        "output": {"impressions_est": impressions_est, "ctr_est": ctr_est},
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }

    yield "log", {"message": "生成结构化策略 JSON（占位模板，第 7 章替换为 LLM 输出）"}

    strategy_json = {
        "platform": request.platform,
        "budget": float(request.budget),
        "duration_days": request.duration_days,
        "audience": request.audience,
        "goal": request.goal,
        "constraints": request.constraints,
        "daily_budget": float(daily_budget),
        "phases": [
            {"name": "预热期", "days": max(1, request.duration_days // 5), "budget_ratio": 0.2},
            {"name": "放量期", "days": max(1, request.duration_days * 3 // 5), "budget_ratio": 0.5},
            {"name": "收尾期", "days": max(1, request.duration_days // 5), "budget_ratio": 0.3},
        ],
        "ad_copies": copies,
        "bid_suggestion": {"mode": "oCPM", "suggested_bid": 80.0},
        "performance_estimate": {
            "impressions_est": impressions_est,
            "ctr_est": ctr_est,
            "cpc_est": 1.2,
        },
    }
    yield "result", {"strategy": strategy_json}
