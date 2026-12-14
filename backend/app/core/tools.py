"""工具定义与实现（开发指南 7.3，位于 core/tools.py）。

每个工具：明确签名 + docstring + 类型注解；统一 `(args, ctx)` 签名便于注册表调度。
- 确定性工具（预算拆分/效果预估/政策查询）：纯函数实现，可单测；
- generate_ad_copy：模板生成（第 8 章可升级为 LLM 生成）；
- save_to_memory：写 Redis 长期偏好（见 core/memory.py）。
第 9 章 RAG 就绪后，query_platform_policy 将改为检索增强实现。
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.core.memory import get_memory

# ---------- 工具上下文与注册表 ----------


@dataclass(frozen=True)
class ToolContext:
    """工具执行上下文：当前用户与 RAG 检索结果。"""

    user_id: int | None = None
    rag_context: str | None = None


@dataclass(frozen=True)
class Tool:
    """工具定义：名称、描述、参数 JSON Schema、异步实现。"""

    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[[dict[str, Any], ToolContext], Awaitable[dict[str, Any]]]


class ToolRegistry:
    """工具注册表：LLM 只能看到 schemas() 暴露的工具清单。"""

    def __init__(self, tools: list[Tool]) -> None:
        self._tools: dict[str, Tool] = {tool.name: tool for tool in tools}

    def schemas(self) -> list[dict[str, Any]]:
        """返回注入提示词的工具清单（名称 + 描述 + 参数）。"""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
            for tool in self._tools.values()
        ]

    def has(self, name: str) -> bool:
        """判断工具是否已注册。"""
        return name in self._tools

    async def execute(
        self, name: str, args: dict[str, Any], ctx: ToolContext
    ) -> dict[str, Any]:
        """执行工具；未知工具或执行异常都返回 error 结果而不中断循环（降级）。"""
        tool = self._tools.get(name)
        if tool is None:
            return {"error": f"未知工具：{name}"}
        try:
            return await tool.func(args, ctx)
        except Exception as exc:  # noqa: BLE001  工具失败不中断 Agent 主循环
            return {"error": f"工具 {name} 执行失败：{exc}"}


# ---------- 工具实现 ----------

# 平台政策静态知识（第 9 章 RAG 就绪前的最小可用版本）
_PLATFORM_POLICIES: dict[str, list[str]] = {
    "douyin": [
        "禁止绝对化用语（最、第一、全网最低）",
        "医疗、金融类广告需提交行业资质",
        "落地页内容需与广告主经营范围一致",
    ],
    "wechat": [
        "朋友圈广告需遵守《微信外部链接内容管理规范》",
        "禁止诱导分享与虚假抽奖",
        "金融产品需明确风险提示",
    ],
    "weibo": [
        "需标注广告来源（广告标识）",
        "禁止蹭热点误导用户",
        "医疗健康内容需资质审核",
    ],
    "xiaohongshu": [
        "笔记广告需标注利益相关声明",
        "禁止虚假种草与刷量内容",
        "化妆品功效宣称需有依据",
    ],
}

# 各营销目标的阶段预算占比（预热/放量/收尾）
_GOAL_PHASE_RATIOS: dict[str, tuple[float, float, float]] = {
    "awareness": (0.3, 0.4, 0.3),
    "conversion": (0.2, 0.5, 0.3),
    "traffic": (0.25, 0.5, 0.25),
}

# 平台 CPM（元/千次曝光）与目标基准 CTR（用于效果预估）
_PLATFORM_CPM: dict[str, float] = {
    "douyin": 40.0,
    "wechat": 60.0,
    "weibo": 30.0,
    "xiaohongshu": 50.0,
}
_GOAL_BASE_CTR: dict[str, float] = {
    "awareness": 0.015,
    "conversion": 0.025,
    "traffic": 0.02,
}


async def query_platform_policy(
    args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """查询平台投放政策摘要（RAG 检索优先，静态知识降级，见第 9 章）。

    Args:
        args: {"platform": str}
        ctx: 工具上下文（rag_context 已由 agent 预检索时直接复用）。

    Returns:
        {"platform": str, "summary": str, "references": list[str], "source": "rag"|"static"}
    """
    platform = str(args.get("platform", ""))
    if platform not in _PLATFORM_POLICIES and platform != "general":
        return {"error": f"未知平台：{platform}"}

    # 优先使用 agent 预检索的 RAG 上下文（已按平台过滤）
    if ctx.rag_context:
        return {
            "platform": platform,
            "summary": ctx.rag_context[:600],
            "references": [],
            "source": "rag",
        }

    # 未预检索时实时检索一次
    try:
        from app.rag.retriever import get_retriever

        retriever = await get_retriever()
        chunks = await retriever.retrieve(
            f"{platform} 广告投放政策 审核规则", top_k=3, platform=platform
        )
        if chunks:
            return {
                "platform": platform,
                "summary": "；".join(chunk.content[:120] for chunk in chunks),
                "references": [chunk.title for chunk in chunks],
                "source": "rag",
            }
    except Exception:  # noqa: BLE001  检索失败降级静态知识，不中断 Agent
        pass

    # 降级：静态知识（第 9 章 RAG 就绪前的最小可用版本）
    rules = _PLATFORM_POLICIES.get(platform)
    if rules is None:
        return {"error": f"暂无平台政策数据：{platform}"}
    return {"platform": platform, "summary": "；".join(rules), "references": [], "source": "static"}


async def calculate_budget_split(
    args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """按周期与营销目标拆分预算（确定性计算）。

    Args:
        args: {"budget": number, "duration_days": int, "goal": str}

    Returns:
        {"daily_budget": float, "phases": [{name, days, budget_ratio, budget}]}
    """
    budget = float(args.get("budget", 0))
    duration_days = int(args.get("duration_days", 0))
    goal = str(args.get("goal", "conversion"))
    if budget <= 0 or duration_days <= 0:
        return {"error": "预算与周期必须为正数"}

    ratios = _GOAL_PHASE_RATIOS.get(goal, _GOAL_PHASE_RATIOS["conversion"])
    names = ("预热期", "放量期", "收尾期")
    raw_days = (duration_days // 5, duration_days * 3 // 5, duration_days // 5)
    # 天数取整后补齐差额，保证总和等于 duration_days
    days = [max(1, d) for d in raw_days]
    days[1] += duration_days - sum(days)

    phases = [
        {
            "name": name,
            "days": day,
            "budget_ratio": ratio,
            "budget": round(budget * ratio, 2),
        }
        for name, day, ratio in zip(names, days, ratios)
    ]
    return {
        "daily_budget": round(budget / duration_days, 2),
        "phases": phases,
    }


async def generate_ad_copy(
    args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """生成广告创意文案（模板版，第 8 章可升级为 LLM 生成）。

    Args:
        args: {"product": str, "audience": str, "platform": str}

    Returns:
        {"copies": [{title, body, cta}]}
    """
    product = str(args.get("product") or "我们的产品")
    audience = str(args.get("audience") or "目标用户")
    copies = [
        {
            "title": f"限时福利 | {audience}专属优惠",
            "body": f"专为{audience}打造的{product}解决方案，立即了解。",
            "cta": "立即抢购",
        },
        {
            "title": "口碑之选，错过再等一年",
            "body": f"千万用户信赖的{product}，品质保障，现在下单享额外礼遇。",
            "cta": "查看详情",
        },
        {
            "title": "新人专享首单立减",
            "body": f"针对{audience}的定制化{product}推荐，抢先体验。",
            "cta": "领取优惠",
        },
    ]
    return {"copies": copies}


async def estimate_performance(
    args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """预估投放效果（启发式公式，确定性输出）。

    Args:
        args: {"budget": number, "audience": str, "platform": str}

    Returns:
        {"impressions_est": int, "ctr_est": float, "cpc_est": float}
    """
    budget = float(args.get("budget", 0))
    platform = str(args.get("platform", ""))
    audience = str(args.get("audience", ""))
    goal = str(args.get("goal", "conversion"))
    if budget <= 0:
        return {"error": "预算必须为正数"}

    cpm = _PLATFORM_CPM.get(platform, 40.0)
    ctr = _GOAL_BASE_CTR.get(goal, _GOAL_BASE_CTR["conversion"])
    # 受众描述越具体，CTR 略高（简单启发式）
    if len(audience) >= 10:
        ctr *= 1.1
    impressions_est = int(budget / cpm * 1000)
    clicks_est = int(impressions_est * ctr)
    cpc_est = round(budget / clicks_est, 2) if clicks_est > 0 else 0.0
    return {
        "impressions_est": impressions_est,
        "ctr_est": round(ctr, 4),
        "cpc_est": cpc_est,
    }


async def save_to_memory(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    """保存用户长期偏好到 Redis。

    Args:
        args: {"preference": str}
        ctx: 需要 user_id（未登录时跳过）。

    Returns:
        {"status": "ok"} 或 {"error": ...}
    """
    preference = str(args.get("preference", "")).strip()
    if not preference:
        return {"error": "偏好内容不能为空"}
    if ctx.user_id is None:
        return {"error": "未登录用户无法保存偏好"}
    memory = get_memory()
    memory.save_preference(ctx.user_id, preference)
    return {"status": "ok"}


# ---------- 默认注册表 ----------

TOOLS = [
    Tool(
        name="query_platform_policy",
        description="查询目标平台的投放政策与审核规则",
        parameters={
            "type": "object",
            "properties": {"platform": {"type": "string"}},
            "required": ["platform"],
        },
        func=query_platform_policy,
    ),
    Tool(
        name="calculate_budget_split",
        description="按周期与营销目标拆分预算，返回分日预算与阶段分配",
        parameters={
            "type": "object",
            "properties": {
                "budget": {"type": "number"},
                "duration_days": {"type": "integer"},
                "goal": {"type": "string"},
            },
            "required": ["budget", "duration_days"],
        },
        func=calculate_budget_split,
    ),
    Tool(
        name="generate_ad_copy",
        description="生成广告创意文案（标题 + 正文 + CTA）",
        parameters={
            "type": "object",
            "properties": {
                "product": {"type": "string"},
                "audience": {"type": "string"},
                "platform": {"type": "string"},
            },
            "required": ["audience"],
        },
        func=generate_ad_copy,
    ),
    Tool(
        name="estimate_performance",
        description="预估投放效果（曝光量、CTR、CPC）",
        parameters={
            "type": "object",
            "properties": {
                "budget": {"type": "number"},
                "audience": {"type": "string"},
                "platform": {"type": "string"},
                "goal": {"type": "string"},
            },
            "required": ["budget"],
        },
        func=estimate_performance,
    ),
    Tool(
        name="save_to_memory",
        description="保存用户的长期投放偏好",
        parameters={
            "type": "object",
            "properties": {"preference": {"type": "string"}},
            "required": ["preference"],
        },
        func=save_to_memory,
    ),
]

registry = ToolRegistry(TOOLS)
