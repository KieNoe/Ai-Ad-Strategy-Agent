"""Agent 主循环（手写，不依赖 LangChain；开发指南 7.1 / 7.4 / 第 8 章）。

流程：Planning → Tool Use Loop → Memory → 结构化输出 → Guardrails（含修复与合理性校验）。
事件协议（供 app.api.strategy 消费，与第 5 章 SSE 契约一致）：
- ("log", {"message": str})                                      思考过程
- ("task", {step_name, tool_name, input, output, latency_ms,
            prompt_tokens?, completion_tokens?})                 步骤/工具/LLM 调用记录
- ("result", {"strategy": dict})                                 最终结构化策略
- ("error", {"msg": str})                                        由 API 层在异常时补充
"""

import logging
import time
from collections.abc import AsyncGenerator
from typing import Any

from app.core import guardrails
from app.core.llm import DeepSeekLLM
from app.core.schemas import PlanSchema, StrategySchema
from app.core.tools import ToolContext, registry
from app.schemas.strategy import GenerateRequest

logger = logging.getLogger(__name__)


async def run(
    request: GenerateRequest,
    user_id: int | None = None,
    rag_context: str | None = None,
) -> AsyncGenerator[tuple[str, dict], None]:
    """执行策略生成主循环（7.4 伪代码 + 第 8 章 Guardrails 强化的工程实现）。

    Args:
        request: 用户的结构化投放目标（5.3 GenerateRequest）。
        user_id: 当前用户 id（save_to_memory 工具需要）。
        rag_context: RAG 检索到的政策片段（第 9 章接入，当前为 None）。

    Yields:
        (event_type, payload) 元组，由 API 层格式化为 SSE。
    """
    llm = DeepSeekLLM()
    history: list[dict[str, Any]] = []

    def usage_tokens() -> dict[str, int | None]:
        """取最近一次 LLM 调用的 token 用量（无则 None）。"""
        usage = llm.last_usage or {}
        return {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }

    # [0] RAG：检索平台政策上下文（带 Redis 缓存，见 8.3/9.1；失败降级为空不阻塞）
    if rag_context is None:
        rag_context = await _retrieve_policy_context(request)
    if rag_context:
        yield "log", {"message": f"RAG 已注入平台政策上下文（{len(rag_context)} 字符）"}

    ctx = ToolContext(user_id=user_id, rag_context=rag_context)

    # [1] Planning：生成执行计划（token 用量落 task 事件，8.3）
    yield "log", {"message": "规划执行步骤…"}
    started = time.perf_counter()
    plan = await llm.plan(request)
    plan_latency_ms = int((time.perf_counter() - started) * 1000)
    yield "task", {
        "step_name": "llm_plan",
        "tool_name": None,
        "input": {
            "platform": request.platform,
            "budget": str(request.budget),
            "goal": request.goal,
        },
        "output": {"steps": [step.tool for step in plan.steps]},
        "latency_ms": plan_latency_ms,
        **usage_tokens(),
    }
    if not plan.steps:
        yield "log", {"message": "模型未给出执行步骤，直接进入汇总"}
    else:
        yield "log", {
            "message": f"执行计划共 {len(plan.steps)} 步：{' → '.join(step.tool for step in plan.steps)}"
        }

    # [2] Tool Use Loop：逐步决策 → 调用 → 记录（异常降级不中断）
    for step in plan.steps:
        yield "log", {"message": f"调用工具 {step.tool}（{step.reason or '无说明'}）"}
        started = time.perf_counter()
        result = await registry.execute(step.tool, step.args, ctx)
        latency_ms = int((time.perf_counter() - started) * 1000)
        yield "task", {
            "step_name": step.tool,
            "tool_name": step.tool,
            "input": step.args,
            "output": result,
            "latency_ms": latency_ms,
        }
        history.append({"step": step.model_dump(), "result": result})

    # [3] Memory：短期历史已随循环累积；长期偏好读取（故障不阻塞）
    preferences = _load_preferences(user_id)
    if preferences:
        yield "log", {"message": f"已加载 {len(preferences)} 条历史偏好"}

    # [4] 结构化输出 + [5] Guardrails：修复 → 校验 → 合理性 → 重试 → 降级
    yield "log", {"message": "汇总工具结果，生成结构化策略 JSON…"}
    parsed: StrategySchema | None = None
    ok = False
    error: str | None = None
    for attempt in range(llm.max_retries + 1):
        started = time.perf_counter()
        if attempt == 0:
            raw = await llm.finalize(request, history, rag_context)
        else:
            yield "log", {"message": f"校验失败（{error}），第 {attempt} 次重试"}
            raw = await llm.finalize_with_feedback(
                request, history, rag_context, error or ""
            )
        latency_ms = int((time.perf_counter() - started) * 1000)
        yield "task", {
            "step_name": f"llm_finalize{'（重试）' if attempt else ''}",
            "tool_name": None,
            "input": {"attempt": attempt + 1, "feedback": error},
            "output": {"raw_length": len(raw)},
            "latency_ms": latency_ms,
            **usage_tokens(),
        }

        # 2.5 字段修复 + 校验
        parsed, ok, error = guardrails.validate(
            raw, StrategySchema, repairer=guardrails.repair_strategy
        )
        # 3.5 合理性校验（8.2：拦截数值幻觉）
        if ok and parsed is not None:
            issues = guardrails.sanity_check(parsed, request)
            if issues:
                ok = False
                error = "合理性校验未通过：" + "; ".join(issues)
                yield "log", {"message": error}
        if ok:
            break

    if not ok or parsed is None:
        yield "log", {"message": f"重试 {llm.max_retries} 次仍失败，使用规则模板降级"}
        parsed = guardrails.build_fallback(request)

    yield "result", {"strategy": parsed.model_dump()}


def _load_preferences(user_id: int | None) -> list[str]:
    """读取长期偏好（失败不影响主流程）。"""
    if user_id is None:
        return []
    try:
        from app.core.memory import get_memory

        return get_memory().get_preferences(user_id, limit=5)
    except Exception as exc:  # noqa: BLE001  记忆故障不阻塞生成
        logger.warning("读取长期偏好失败：%s", exc)
        return []


async def _retrieve_policy_context(request: GenerateRequest) -> str | None:
    """检索平台政策上下文（RAG，见第 9 章）；任何失败都返回 None 降级。"""
    try:
        from app.rag.retriever import get_retriever

        retriever = await get_retriever()
        return await retriever.get_context(request)
    except Exception as exc:  # noqa: BLE001  RAG 故障不阻塞策略生成
        logger.warning("RAG 检索失败，降级为无政策上下文：%s", exc)
        return None


__all__ = ["run", "PlanSchema"]
