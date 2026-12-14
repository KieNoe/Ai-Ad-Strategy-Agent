"""Agent 主循环单元测试（开发指南 7.5：为 run() 写单元测试）。

通过 FakeLLM 替换 DeepSeek 调用，不发起真实网络请求；
覆盖：正常流程、markdown 包裹重试、重试耗尽降级、未知工具降级、工具计算正确性。
"""

import json

import pytest

from app.core import agent
from app.core.memory import Memory
from app.core.schemas import PlanSchema, StrategySchema
from app.core.tools import (
    ToolContext,
    calculate_budget_split,
    estimate_performance,
    query_platform_policy,
    registry,
    save_to_memory,
)
from app.schemas.strategy import GenerateRequest

# ---------- FakeLLM ----------


class FakeLLM:
    """按脚本返回 plan/finalize 结果的假 LLM。"""

    def __init__(self, plan_steps: list[dict], responses: list[str]) -> None:
        self._plan = PlanSchema.model_validate({"steps": plan_steps})
        self._responses = list(responses)
        self.max_retries = 3
        self.last_usage: dict[str, int] | None = None

    async def plan(self, request, history=None):
        return self._plan

    async def finalize(self, request, history, rag_context=None):
        return self._responses.pop(0)

    async def finalize_with_feedback(self, request, history, rag_context, error):
        return self._responses.pop(0)


def valid_strategy_json() -> str:
    """构造一份合法的策略 JSON（基于 StrategySchema，保证契约一致）。"""
    return json.dumps(
        StrategySchema(
            platform="douyin",
            budget=10000,
            duration_days=10,
            audience="18-30岁都市白领",
            goal="conversion",
            constraints=None,
            daily_budget=1000,
            phases=[
                {"name": "预热期", "days": 2, "budget_ratio": 0.2, "budget": 2000},
                {"name": "放量期", "days": 6, "budget_ratio": 0.5, "budget": 5000},
                {"name": "收尾期", "days": 2, "budget_ratio": 0.3, "budget": 3000},
            ],
            ad_copies=[
                {"title": "限时福利", "body": "专属优惠", "cta": "立即抢购"},
            ],
            bid_suggestion={"mode": "oCPM", "suggested_bid": 80},
            performance_estimate={"impressions_est": 250000, "ctr_est": 0.025, "cpc_est": 1.2},
        ).model_dump()
    )


async def collect(agen) -> list[tuple[str, dict]]:
    """收集异步生成器的全部事件。"""
    return [event async for event in agen]


def make_request(**overrides) -> GenerateRequest:
    payload = {
        "platform": "douyin",
        "budget": 10000,
        "duration_days": 10,
        "audience": "18-30岁都市白领",
        "goal": "conversion",
    }
    payload.update(overrides)
    return GenerateRequest(**payload)


# ---------- 主循环 ----------


@pytest.mark.asyncio
async def test_run_happy_path(monkeypatch) -> None:
    """正常流程：计划 → 工具调用 → 校验通过 → result 事件。"""
    fake = FakeLLM(
        plan_steps=[
            {"tool": "calculate_budget_split", "args": {"budget": 10000, "duration_days": 10, "goal": "conversion"}},
            {"tool": "estimate_performance", "args": {"budget": 10000, "platform": "douyin", "goal": "conversion"}},
        ],
        responses=[valid_strategy_json()],
    )
    monkeypatch.setattr(agent, "DeepSeekLLM", lambda: fake)

    events = await collect(agent.run(make_request(), user_id=1))

    # 工具步骤事件（llm_plan/llm_finalize 事件不含 tool_name）
    task_events = [p for t, p in events if t == "task" and p.get("tool_name")]
    result_events = [p for t, p in events if t == "result"]
    assert len(task_events) == 2
    assert len(result_events) == 1

    strategy = result_events[0]["strategy"]
    assert strategy["daily_budget"] == 1000
    assert abs(sum(p["budget_ratio"] for p in strategy["phases"]) - 1.0) < 1e-6
    # 工具真实结果应进入 LLM 历史（由 finalize 消费）
    assert task_events[0]["output"]["daily_budget"] == 1000.0


@pytest.mark.asyncio
async def test_run_retry_after_markdown_garbage(monkeypatch) -> None:
    """第一次输出被 markdown 包裹且缺字段 → 重试后成功（8.1 方案 1+3）。"""
    garbage = '好的，这是策略：```json\n{"platform": "douyin"}\n```'
    fake = FakeLLM(
        plan_steps=[{"tool": "calculate_budget_split", "args": {"budget": 10000, "duration_days": 10, "goal": "conversion"}}],
        responses=[garbage, valid_strategy_json()],
    )
    monkeypatch.setattr(agent, "DeepSeekLLM", lambda: fake)

    events = await collect(agent.run(make_request(), user_id=1))

    retry_logs = [p for t, p in events if t == "log" and "重试" in p.get("message", "")]
    assert len(retry_logs) == 1
    result_events = [p for t, p in events if t == "result"]
    assert result_events[0]["strategy"]["goal"] == "conversion"


@pytest.mark.asyncio
async def test_run_fallback_after_max_retries(monkeypatch) -> None:
    """持续输出垃圾 → 规则模板降级，前端仍可用结果（8.1 方案四）。"""
    fake = FakeLLM(
        plan_steps=[],
        responses=["完全不是JSON", "还是不是", "依然不是", "最后一次"],
    )
    monkeypatch.setattr(agent, "DeepSeekLLM", lambda: fake)

    events = await collect(agent.run(make_request(), user_id=1))

    fallback_logs = [p for t, p in events if t == "log" and "降级" in p.get("message", "")]
    assert fallback_logs, "应记录降级日志"
    strategy = [p for t, p in events if t == "result"][0]["strategy"]
    assert strategy["daily_budget"] == 1000  # 10000 / 10 天
    assert strategy["platform"] == "douyin"


@pytest.mark.asyncio
async def test_run_unknown_tool_degrades(monkeypatch) -> None:
    """计划中出现未注册工具 → 返回 error 结果但不中断循环。"""
    fake = FakeLLM(
        plan_steps=[
            {"tool": "not_a_tool", "args": {}},
            {"tool": "calculate_budget_split", "args": {"budget": 10000, "duration_days": 10, "goal": "conversion"}},
        ],
        responses=[valid_strategy_json()],
    )
    monkeypatch.setattr(agent, "DeepSeekLLM", lambda: fake)

    events = await collect(agent.run(make_request(), user_id=1))

    task_events = [p for t, p in events if t == "task" and p.get("tool_name")]
    assert len(task_events) == 2
    assert "error" in task_events[0]["output"]
    assert task_events[1]["output"]["daily_budget"] == 1000.0


# ---------- 工具 ----------


@pytest.mark.asyncio
async def test_budget_split_math() -> None:
    """预算拆分：天数和比例守恒。"""
    result = await calculate_budget_split(
        {"budget": 10000, "duration_days": 10, "goal": "conversion"},
        ToolContext(),
    )
    assert result["daily_budget"] == 1000.0
    assert sum(p["days"] for p in result["phases"]) == 10
    assert abs(sum(p["budget_ratio"] for p in result["phases"]) - 1.0) < 1e-6
    assert sum(p["budget"] for p in result["phases"]) == pytest.approx(10000, abs=0.01)


@pytest.mark.asyncio
async def test_budget_split_invalid_input() -> None:
    """非法入参返回 error 而非抛异常。"""
    result = await calculate_budget_split({"budget": 0, "duration_days": 0, "goal": "conversion"}, ToolContext())
    assert "error" in result


@pytest.mark.asyncio
async def test_estimate_performance_positive() -> None:
    """效果预估：各指标为正数。"""
    result = await estimate_performance(
        {"budget": 10000, "platform": "douyin", "audience": "18-30岁都市白领", "goal": "conversion"},
        ToolContext(),
    )
    assert result["impressions_est"] > 0
    assert 0 < result["ctr_est"] < 1
    assert result["cpc_est"] > 0


@pytest.mark.asyncio
async def test_query_platform_policy() -> None:
    """政策查询：已知平台有摘要，未知平台报错。"""
    ok = await query_platform_policy({"platform": "douyin"}, ToolContext())
    assert "summary" in ok
    bad = await query_platform_policy({"platform": "unknown"}, ToolContext())
    assert "error" in bad


@pytest.mark.asyncio
async def test_save_to_memory_with_fake_redis(monkeypatch) -> None:
    """save_to_memory：经假 Redis 落库并可读回。"""

    class FakeRedis:
        def __init__(self):
            self.store: dict[str, list[str]] = {}

        def ping(self):
            return True

        def rpush(self, key, value):
            self.store.setdefault(key, []).append(value)

        def ltrim(self, key, start, end):
            self.store[key] = self.store[key][start:]

        def lrange(self, key, start, end):
            return self.store.get(key, [])[start:]

        def delete(self, key):
            self.store.pop(key, None)

    import app.core.memory as memory_module

    monkeypatch.setattr(memory_module, "_memory", Memory(client=FakeRedis()))

    ctx = ToolContext(user_id=42)
    result = await save_to_memory({"preference": "偏好工作日投放"}, ctx)
    assert result == {"status": "ok"}
    assert memory_module.get_memory().get_preferences(42) == ["偏好工作日投放"]

    # 未登录时保存被拒绝
    anon = await save_to_memory({"preference": "x"}, ToolContext())
    assert "error" in anon


def test_registry_exposes_five_tools() -> None:
    """注册表应暴露 7.3 节定义的全部 5 个工具。"""
    names = {schema["name"] for schema in registry.schemas()}
    assert names == {
        "query_platform_policy",
        "calculate_budget_split",
        "generate_ad_copy",
        "estimate_performance",
        "save_to_memory",
    }


@pytest.mark.asyncio
async def test_registry_tool_exception_degrades() -> None:
    """工具执行异常（含超时）返回 error 结果而不抛出（10.2 工具降级场景）。"""
    from app.core.tools import Tool, ToolContext, ToolRegistry

    async def broken_tool(args, ctx):
        raise TimeoutError("模拟工具超时")

    custom = ToolRegistry(
        [Tool(name="broken", description="必炸工具", parameters={}, func=broken_tool)]
    )
    result = await custom.execute("broken", {}, ToolContext())
    assert "error" in result
    assert "broken" in result["error"]
