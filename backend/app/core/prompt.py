"""提示词模板（开发指南 7.2，位于 core/prompt.py）。

版本迭代记录（保留注释对比，便于面试讲述演进）：
- v1（无 RAG）：仅表单字段 + 工具列表，无政策上下文；
- v2（加 RAG 引用）：用户提示词注入 RAG 检索到的政策片段与来源；
- v3（强约束 JSON）：系统提示词明确"只输出合法 JSON，不含 markdown
  标记与任何解释"，配合 Guardrails 四级方案（第 8 章）将解析失败率打到 <1%；
- v3.1（第 8 章强化）：Finalize 提示词增加 JSON 骨架示例（few-shot），
  针对真实失败样本（缺 bid_suggestion 嵌套字段、constraints 类型错误）定向修复。
"""

from typing import Any

from app.core.schemas import StrategySchema
from app.schemas.strategy import GenerateRequest

# ---------- 系统提示词（v3：角色 + 工具列表 + 输出强约束） ----------

PLANNING_SYSTEM_PROMPT = """你是一名资深广告投放策略专家，负责根据用户的投放目标规划执行步骤。

你可以使用以下工具（只能选择列表中的工具）：
- query_platform_policy(platform): 查询目标平台的投放政策与审核规则
- calculate_budget_split(budget, duration_days, goal): 按周期与目标拆分预算
- generate_ad_copy(product, audience, platform): 生成广告创意文案
- estimate_performance(budget, audience, platform): 预估投放效果（CTR/CPC）
- save_to_memory(preference): 保存用户的长期偏好（仅当用户明确提出偏好时使用）

输出要求（必须严格遵守）：
1. 只输出合法 JSON，不要包含 markdown 代码块标记或任何解释文字；
2. JSON 结构：{"steps": [{"tool": "工具名", "args": {...}, "reason": "理由"}]}；
3. steps 按合理顺序排列，通常 2-4 步，不要超过 5 步。"""

FINALIZE_SYSTEM_PROMPT = """你是一名资深广告投放策略专家，负责根据执行计划与工具结果生成最终的结构化投放策略。

输出要求（必须严格遵守）：
1. 只输出合法 JSON，不要包含 markdown 代码块标记或任何解释文字；
2. JSON 必须包含以下字段：platform, budget, duration_days, audience, goal,
   constraints, daily_budget, phases, ad_copies, bid_suggestion, performance_estimate；
3. phases 每项包含 name/days/budget_ratio/budget，各阶段 budget_ratio 之和为 1；
4. ad_copies 至少 1 条，每项包含 title/body/cta；
5. performance_estimate 包含 impressions_est/ctr_est/cpc_est；
6. 所有数值必须与工具计算结果一致，不允许编造。

JSON 骨架示例（字段名与嵌套结构必须完全一致，仅替换值）：
{
  "platform": "douyin",
  "budget": 10000,
  "duration_days": 10,
  "audience": "18-30岁都市白领",
  "goal": "conversion",
  "constraints": null,
  "daily_budget": 1000,
  "phases": [{"name": "预热期", "days": 2, "budget_ratio": 0.2, "budget": 2000}],
  "ad_copies": [{"title": "标题", "body": "正文", "cta": "立即抢购"}],
  "bid_suggestion": {"mode": "oCPM", "suggested_bid": 80},
  "performance_estimate": {"impressions_est": 250000, "ctr_est": 0.025, "cpc_est": 1.2}
}"""

# ---------- 用户提示词构造 ----------


def build_planning_user_prompt(request: GenerateRequest) -> str:
    """构造 Planning 阶段用户提示词（v1：仅表单字段）。"""
    return f"""请为以下投放目标规划执行步骤：
- 投放平台：{request.platform}
- 总预算：{request.budget} 元
- 投放周期：{request.duration_days} 天
- 目标受众：{request.audience}
- 营销目标：{request.goal}
- 约束条件：{request.constraints or '无'}"""


def build_finalize_user_prompt(
    request: GenerateRequest,
    history: list[dict[str, Any]],
    rag_context: str | None,
) -> str:
    """构造 Finalize 阶段用户提示词（v2：注入 RAG 政策片段）。"""
    steps_text = "\n".join(
        f"- 步骤 {i + 1} 调用 {step['step']['tool']}，结果：{step['result']}"
        for i, step in enumerate(history)
    )
    rag_section = (
        f"\n\n以下是与本平台相关的政策片段（生成策略时必须遵守，并在 policy_references 中标注来源）：\n{rag_context}"
        if rag_context
        else ""
    )
    return f"""投放目标：
- 平台：{request.platform}，预算：{request.budget} 元，周期：{request.duration_days} 天
- 受众：{request.audience}，目标：{request.goal}
- 约束：{request.constraints or '无'}

已完成的工具调用与结果：
{steps_text or '（无）'}
{rag_section}

请基于以上信息生成最终策略 JSON。"""


def build_feedback_user_prompt(
    request: GenerateRequest,
    history: list[dict[str, Any]],
    rag_context: str | None,
    error: str,
) -> str:
    """构造校验失败后的重试提示词（v3 + 8.1 方案三：错误回灌）。"""
    base = build_finalize_user_prompt(request, history, rag_context)
    return f"""{base}

注意：你上一次的输出未通过校验，错误信息如下：
{error}

请修正后重新输出，仍然只输出合法 JSON，不要任何解释。"""


def strategy_json_instruction() -> str:
    """StrategySchema 的 JSON 结构说明（供提示词拼装，保持单一事实来源）。"""
    fields = ", ".join(StrategySchema.model_fields.keys())
    return f"策略 JSON 字段：{fields}"
