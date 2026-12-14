"""集成测试公共夹具。

使用真实 MySQL（docker-compose 提供，见开发指南 10.1：httpx.AsyncClient
+ asgi-lifespan 起 FastAPI app）；每个用例前后清空业务表保证隔离。
DeepSeek 调用通过 FakeLLM mock（10.3），保证测试确定性与零 Token 消耗。
"""

import json

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.schemas import PlanSchema
from app.deps import engine
from app.main import app

# 按 FK 子表优先顺序清空
_TABLES = (
    "execution_results",
    "tasks",
    "chunks",
    "strategies",
    "documents",
    "users",
)


def _truncate_business_tables() -> None:
    """清空业务表数据（保留表结构）。"""
    with engine.begin() as conn:
        for table in _TABLES:
            conn.execute(text(f"DELETE FROM {table}"))


@pytest.fixture
def clean_db():
    """每个用例前后清库（由 test_api.py 通过 pytestmark 显式启用，避免单测依赖 MySQL）。"""
    _truncate_business_tables()
    yield
    _truncate_business_tables()


@pytest.fixture
async def client():
    """带 lifespan 的 ASGI 测试客户端（base_url 仅为标识，不起真实网络）。"""
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac


# ---------- FakeLLM：mock DeepSeek（10.3） ----------

# 默认执行计划：四个确定性工具（与真实 LLM 常见规划一致）
DEFAULT_PLAN_STEPS = [
    {"tool": "query_platform_policy", "args": {"platform": "douyin"}},
    {
        "tool": "calculate_budget_split",
        "args": {"budget": 10000, "duration_days": 10, "goal": "conversion"},
    },
    {
        "tool": "generate_ad_copy",
        "args": {"audience": "18-30岁都市白领", "platform": "douyin"},
    },
    {
        "tool": "estimate_performance",
        "args": {"budget": 10000, "platform": "douyin", "goal": "conversion"},
    },
]


def build_valid_strategy_json() -> str:
    """构造与默认请求（10000 元 / 10 天 / douyin）自洽的合法策略 JSON。"""
    return json.dumps(
        {
            "platform": "douyin",
            "budget": 10000,
            "duration_days": 10,
            "audience": "18-30岁都市白领",
            "goal": "conversion",
            "constraints": None,
            "daily_budget": 1000,
            "phases": [
                {"name": "预热期", "days": 2, "budget_ratio": 0.2, "budget": 2000},
                {"name": "放量期", "days": 6, "budget_ratio": 0.5, "budget": 5000},
                {"name": "收尾期", "days": 2, "budget_ratio": 0.3, "budget": 3000},
            ],
            "ad_copies": [
                {"title": "限时福利", "body": "白领专属优惠", "cta": "立即抢购"}
            ],
            "bid_suggestion": {"mode": "oCPM", "suggested_bid": 80},
            "performance_estimate": {
                "impressions_est": 250000,
                "ctr_est": 0.025,
                "cpc_est": 1.2,
            },
        },
        ensure_ascii=False,
    )


class FakeLLM:
    """按脚本返回 plan/finalize 结果的假 LLM（不发任何网络请求）。"""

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


@pytest.fixture
def mock_llm(monkeypatch):
    """将 agent 的 DeepSeekLLM 替换为 FakeLLM。

    用法：mock_llm() 使用默认计划与合法输出；
          mock_llm(responses=["垃圾", ...]) 自定义 finalize 脚本。
    """

    def _setup(plan_steps=None, responses=None):
        fake = FakeLLM(
            plan_steps if plan_steps is not None else DEFAULT_PLAN_STEPS,
            responses if responses is not None else [build_valid_strategy_json()],
        )
        monkeypatch.setattr("app.core.agent.DeepSeekLLM", lambda: fake)
        return fake

    return _setup


@pytest.fixture
def no_rag(monkeypatch):
    """禁用 RAG 检索（模拟 Chroma 故障），验证降级链路（10.2 工具降级场景）。"""

    async def broken_get_retriever():
        raise RuntimeError("模拟 Chroma 故障")

    monkeypatch.setattr("app.rag.retriever.get_retriever", broken_get_retriever)
