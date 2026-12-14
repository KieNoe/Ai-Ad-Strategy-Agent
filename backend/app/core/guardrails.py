"""结构化输出校验、修复与降级（开发指南 7.4 [5] / 第 8 章）。

第 8 章攻坚后的四级+方案总览：
1. Prompt 强约束 + few-shot 示例（见 core/prompt.py v3）；
2. 代码清洗（strip_markdown / extract_json_object）；
   2.5 字段修复（repair_strategy）：缺失的嵌套字段按顶层数据推导补全，
       数字字符串强转——把"可救的输出"救回来，直接压低失败率；
3. 校验重试（agent.py 调用 finalize_with_feedback，最多 3 次）；
   3.5 合理性校验（sanity_check）：第二个轻量校验器，拦截数值幻觉
       （如 100 元预算宣称千万曝光，见 8.2）；
4. 降级兜底（build_fallback：基于表单字段的规则模板）。
"""

import json
import re
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.schemas import StrategySchema
from app.schemas.strategy import GenerateRequest

T = TypeVar("T", bound=BaseModel)

# 匹配 ```json ... ``` 或 ``` ... ``` 代码块
_MARKDOWN_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def strip_markdown(raw: str) -> str:
    """剥离 markdown 代码块标记（8.1 排查方向 1）。"""
    match = _MARKDOWN_FENCE.search(raw)
    if match:
        return match.group(1).strip()
    return raw.strip()


def extract_json_object(text: str) -> str:
    """截取首个 `{` 到最后一个 `}` 之间的内容（8.1 排查方向 2）。"""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return text
    return text[start : end + 1]


# ---------- 2.5 字段修复 ----------


def _num(value: object) -> float | None:
    """尽量把值转成 float（兼容数字字符串）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _default_phases(budget: float, duration_days: int) -> list[dict]:
    """按 20/50/30 生成默认阶段划分（与 build_fallback 一致）。"""
    ratios = (0.2, 0.5, 0.3)
    names = ("预热期", "放量期", "收尾期")
    raw_days = (duration_days // 5, duration_days * 3 // 5, duration_days // 5)
    days = [max(1, d) for d in raw_days]
    days[1] += duration_days - sum(days)
    return [
        {
            "name": name,
            "days": day,
            "budget_ratio": ratio,
            "budget": round(budget * ratio, 2),
        }
        for name, day, ratio in zip(names, days, ratios)
    ]


def repair_strategy(data: dict) -> dict:
    """修复 LLM 输出的常见缺陷：缺失嵌套字段补全、数字字符串强转、类型纠正。

    只"补缺"不"覆盖"：模型已给出的字段保持原样，避免篡改生成内容。
    """
    data = dict(data)
    budget = _num(data.get("budget")) or 0.0
    duration_raw = _num(data.get("duration_days"))
    duration = int(duration_raw) if duration_raw and duration_raw > 0 else 1

    # 数字字符串 → 数值（8.1 排查方向 3）
    for key in ("budget", "duration_days", "daily_budget"):
        if key in data and isinstance(data[key], str):
            coerced = _num(data[key])
            if coerced is not None:
                data[key] = int(coerced) if key == "duration_days" else coerced

    # daily_budget 缺失或非法 → 由预算/周期推导
    if _num(data.get("daily_budget")) is None:
        data["daily_budget"] = round(budget / duration, 2) if budget else 0

    # constraints 非字符串 → 序列化或置空
    constraints = data.get("constraints")
    if constraints is not None and not isinstance(constraints, str):
        data["constraints"] = (
            json.dumps(constraints, ensure_ascii=False)
            if isinstance(constraints, (dict, list))
            else str(constraints)
        )

    # 嵌套对象缺失或类型错误 → 按顶层数据推导默认值
    if not isinstance(data.get("bid_suggestion"), dict):
        data["bid_suggestion"] = {
            "mode": "oCPM",
            "suggested_bid": round(budget / duration / 100, 2) if budget else 0,
        }
    if not isinstance(data.get("performance_estimate"), dict):
        data["performance_estimate"] = {
            "impressions_est": int(budget * 10),
            "ctr_est": 0.02,
            "cpc_est": 1.2,
        }
    if not isinstance(data.get("phases"), list) or not data["phases"]:
        data["phases"] = _default_phases(budget, duration)
    if not isinstance(data.get("ad_copies"), list) or not data["ad_copies"]:
        data["ad_copies"] = [
            {"title": "限时福利", "body": "专属优惠，立即了解。", "cta": "立即抢购"}
        ]
    if not isinstance(data.get("policy_references"), list):
        data["policy_references"] = []
    return data


# ---------- 校验入口 ----------


def validate(
    raw: str,
    model: type[T],
    repairer: Callable[[dict], dict] | None = None,
) -> tuple[T | None, bool, str | None]:
    """校验 LLM 原文：清洗 → 提取 → （可选）修复 → Pydantic 校验。

    Args:
        raw: LLM 原始输出文本。
        model: 目标 Pydantic 模型（StrategySchema）。
        repairer: 可选的 dict 修复函数（8.1 方案 2.5）。

    Returns:
        (parsed, ok, error)：error 为可回灌给模型的描述。
    """
    cleaned = strip_markdown(raw)
    json_text = extract_json_object(cleaned)
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        return None, False, f"JSON 解析失败：{exc.msg}（pos {exc.pos}）"
    if not isinstance(data, dict):
        return None, False, "JSON 顶层必须是对象"
    if repairer is not None:
        data = repairer(data)
    try:
        return model.model_validate(data), True, None
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        )
        return None, False, f"字段校验失败：{details}"


# ---------- 3.5 合理性校验（8.2 第二个轻量校验器） ----------


def sanity_check(strategy: StrategySchema, request: GenerateRequest) -> list[str]:
    """数值合理性校验：拦截与表单事实矛盾的幻觉输出。

    检查项（全部围绕"不允许编造"）：
    - 预算/周期/受众必须与请求一致；
    - 日均预算 ≈ 预算/周期；
    - 阶段天数之和 = 周期，预算之和 ≈ 总预算；
    - 预估曝光需在 CPM 20~200 元的合理区间；
    - CTR 需在 0.1%~20% 之间。

    Returns:
        问题列表；空列表表示通过。
    """
    issues: list[str] = []
    budget = float(strategy.budget)
    request_budget = float(request.budget)

    if abs(budget - request_budget) > request_budget * 0.01:
        issues.append(f"预算 {budget} 与请求预算 {request_budget} 不一致")
    if strategy.duration_days != request.duration_days:
        issues.append(
            f"周期 {strategy.duration_days} 与请求周期 {request.duration_days} 不一致"
        )

    expected_daily = request_budget / request.duration_days
    if abs(strategy.daily_budget - expected_daily) > expected_daily * 0.05:
        issues.append(
            f"日均预算 {strategy.daily_budget} 与预算/周期 {expected_daily:.2f} 偏差过大"
        )

    total_days = sum(p.days for p in strategy.phases)
    if total_days != request.duration_days:
        issues.append(f"阶段天数之和 {total_days} 不等于投放周期 {request.duration_days}")
    total_budget = sum(p.budget for p in strategy.phases)
    if abs(total_budget - request_budget) > request_budget * 0.02:
        issues.append(f"阶段预算之和 {total_budget:.2f} 与总预算 {request_budget} 偏差过大")

    impressions = strategy.performance_estimate.impressions_est
    implied_cpm = request_budget / impressions * 1000 if impressions > 0 else 0
    if impressions <= 0:
        issues.append("预估曝光量必须为正")
    elif not (20 <= implied_cpm <= 200):
        issues.append(
            f"预估曝光 {impressions} 隐含 CPM {implied_cpm:.1f} 元，超出 20-200 元合理区间"
        )

    ctr = strategy.performance_estimate.ctr_est
    if not (0.001 <= ctr <= 0.1):
        issues.append(f"预估 CTR {ctr:.3%} 超出 0.1%-10% 合理区间")

    if not strategy.ad_copies:
        issues.append("创意文案不能为空")
    return issues


# ---------- 4. 降级兜底 ----------


def build_fallback(request: GenerateRequest) -> StrategySchema:
    """规则模板降级（8.1 方案四）：基于表单字段机械拼装，保证前端永远有可用结果。"""
    budget = float(request.budget)
    duration_days = request.duration_days
    goal = request.goal

    ratios = {
        "awareness": (0.3, 0.4, 0.3),
        "conversion": (0.2, 0.5, 0.3),
        "traffic": (0.25, 0.5, 0.25),
    }.get(goal, (0.2, 0.5, 0.3))
    names = ("预热期", "放量期", "收尾期")
    raw_days = (duration_days // 5, duration_days * 3 // 5, duration_days // 5)
    days = [max(1, d) for d in raw_days]
    days[1] += duration_days - sum(days)

    return StrategySchema(
        platform=request.platform,
        budget=budget,
        duration_days=duration_days,
        audience=request.audience,
        goal=goal,
        constraints=request.constraints,
        daily_budget=round(budget / duration_days, 2),
        phases=[
            {
                "name": name,
                "days": day,
                "budget_ratio": ratio,
                "budget": round(budget * ratio, 2),
            }
            for name, day, ratio in zip(names, days, ratios)
        ],
        ad_copies=[
            {
                "title": f"限时福利 | {request.audience}专属优惠",
                "body": f"专为{request.audience}打造的解决方案，立即了解。",
                "cta": "立即抢购",
            }
        ],
        bid_suggestion={"mode": "oCPM", "suggested_bid": round(budget / duration_days / 100, 2)},
        performance_estimate={
            "impressions_est": int(budget * 10),
            "ctr_est": 0.02,
            "cpc_est": 1.2,
        },
        policy_references=[],
    )
