"""Guardrails 校验器测试（开发指南 8.1 / 8.4）。

覆盖：
1. 四种失败类型的清洗与校验（markdown 包裹、多余文字、类型错误、截断）；
2. 字段修复（repair_strategy）：缺失嵌套字段补全、数字字符串强转；
3. 合理性校验（sanity_check）：数值幻觉拦截 + 合法输出不误杀；
4. 100 条回放失败率验收（重试 3 次后 <1%），并产出
   docs/05-testing/failure-rate-report.md。
"""

import json
from datetime import date
from pathlib import Path

from app.core.guardrails import (
    build_fallback,
    extract_json_object,
    repair_strategy,
    sanity_check,
    strip_markdown,
    validate,
)
from app.core.schemas import StrategySchema
from app.schemas.strategy import GenerateRequest

REPORT_PATH = (
    Path(__file__).resolve().parents[2] / "docs" / "05-testing" / "failure-rate-report.md"
)


def valid_payload() -> dict:
    """一份合法的策略 JSON dict。"""
    return {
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
        "ad_copies": [{"title": "限时福利", "body": "专属优惠", "cta": "立即抢购"}],
        "bid_suggestion": {"mode": "oCPM", "suggested_bid": 80},
        "performance_estimate": {"impressions_est": 250000, "ctr_est": 0.025, "cpc_est": 1.2},
    }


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


# ---------- 1. 清洗 ----------


def test_strip_markdown_fence() -> None:
    """剥离 ```json 代码块标记。"""
    raw = '```json\n{"a": 1}\n```'
    assert strip_markdown(raw) == '{"a": 1}'


def test_extract_json_with_prose() -> None:
    """剥离 JSON 前后的解释文字。"""
    raw = '好的，这是策略：{"a": {"b": 1}} 希望对你有帮助'
    assert extract_json_object(raw) == '{"a": {"b": 1}}'


def test_extract_json_no_braces() -> None:
    """完全没有 JSON 时原样返回（交由 json.loads 报错）。"""
    assert extract_json_object("没有JSON") == "没有JSON"


# ---------- 2. 校验（四种失败类型，8.1 排查方向） ----------


def test_validate_valid_json() -> None:
    """合法 JSON 校验通过。"""
    parsed, ok, error = validate(json.dumps(valid_payload()), StrategySchema)
    assert ok and error is None
    assert isinstance(parsed, StrategySchema)


def test_validate_markdown_wrapped() -> None:
    """markdown 包裹的合法 JSON 也能通过（方向 1）。"""
    raw = f"```json\n{json.dumps(valid_payload())}\n```"
    parsed, ok, _ = validate(raw, StrategySchema)
    assert ok and parsed is not None


def test_validate_type_error_feedback() -> None:
    """类型错误返回可回灌的错误信息（方向 3）。"""
    payload = valid_payload()
    payload["budget"] = "一万"
    parsed, ok, error = validate(json.dumps(payload), StrategySchema)
    assert not ok and parsed is None
    assert "budget" in (error or "")


def test_validate_truncated_json() -> None:
    """截断的 JSON 报解析失败（方向 4）。"""
    raw = json.dumps(valid_payload())[:50]
    parsed, ok, error = validate(raw, StrategySchema)
    assert not ok and "JSON 解析失败" in (error or "")


def test_validate_extra_text_prefix() -> None:
    """JSON 前有多余文字仍可提取成功（方向 2）。"""
    raw = f"当然，以下是为你生成的策略。\n{json.dumps(valid_payload())}"
    parsed, ok, _ = validate(raw, StrategySchema)
    assert ok


# ---------- 3. 字段修复（8.1 方案 2.5） ----------


def test_repair_fills_missing_bid_suggestion() -> None:
    """缺失 bid_suggestion → 按预算/周期推导补全（第 7 章真实失败样本）。"""
    payload = valid_payload()
    del payload["bid_suggestion"]
    repaired = repair_strategy(payload)
    assert repaired["bid_suggestion"]["mode"] == "oCPM"
    assert repaired["bid_suggestion"]["suggested_bid"] > 0
    _, ok, _ = validate(json.dumps(payload), StrategySchema, repairer=repair_strategy)
    assert ok


def test_repair_fills_missing_performance_estimate() -> None:
    """缺失 performance_estimate → 按预算推导。"""
    payload = valid_payload()
    del payload["performance_estimate"]
    _, ok, _ = validate(json.dumps(payload), StrategySchema, repairer=repair_strategy)
    assert ok


def test_repair_fills_missing_phases_and_copies() -> None:
    """缺失 phases / ad_copies → 默认阶段与通用文案。"""
    payload = valid_payload()
    del payload["phases"], payload["ad_copies"]
    _, ok, _ = validate(json.dumps(payload), StrategySchema, repairer=repair_strategy)
    assert ok


def test_repair_coerces_numeric_strings() -> None:
    """数字字符串（budget:"10000"）→ 数值。"""
    payload = valid_payload()
    payload["budget"] = "10000"
    payload["daily_budget"] = "1000"
    parsed, ok, _ = validate(json.dumps(payload), StrategySchema, repairer=repair_strategy)
    assert ok and parsed is not None
    assert parsed.budget == 10000


def test_repair_fixes_constraints_type() -> None:
    """constraints 为对象 → 序列化为字符串（第 7 章真实失败样本）。"""
    payload = valid_payload()
    payload["constraints"] = {"note": "仅工作日"}
    parsed, ok, _ = validate(json.dumps(payload), StrategySchema, repairer=repair_strategy)
    assert ok and parsed is not None
    assert isinstance(parsed.constraints, str)


def test_repair_does_not_override_present_fields() -> None:
    """修复只补缺不覆盖：已给出的 bid_suggestion 保持原值。"""
    payload = valid_payload()
    payload["bid_suggestion"] = {"mode": "CPC", "suggested_bid": 1.5}
    repaired = repair_strategy(payload)
    assert repaired["bid_suggestion"] == {"mode": "CPC", "suggested_bid": 1.5}


# ---------- 4. 合理性校验（8.2 第二个轻量校验器） ----------


def test_sanity_flags_budget_mismatch() -> None:
    """预算被篡改 → 拦截。"""
    payload = valid_payload()
    payload["budget"] = 99999
    strategy = StrategySchema.model_validate(repair_strategy(payload))
    issues = sanity_check(strategy, make_request())
    assert any("预算" in issue for issue in issues)


def test_sanity_flags_absurd_impressions() -> None:
    """100 元预算宣称 5000 万曝光 → CPM 离谱，拦截。"""
    strategy = StrategySchema.model_validate(
        build_fallback(make_request(budget=100, duration_days=30))
    )
    # 人为把曝光改为 5000 万，模拟幻觉
    hallucinated = strategy.model_copy(
        update={"performance_estimate": strategy.performance_estimate.model_copy(
            update={"impressions_est": 50_000_000}
        )}
    )
    issues = sanity_check(hallucinated, make_request(budget=100, duration_days=30))
    assert any("CPM" in issue for issue in issues)


def test_sanity_flags_absurd_ctr() -> None:
    """CTR 50% → 超出合理区间，拦截。"""
    strategy = build_fallback(make_request())
    hallucinated = strategy.model_copy(
        update={"performance_estimate": strategy.performance_estimate.model_copy(
            update={"ctr_est": 0.5}
        )}
    )
    issues = sanity_check(hallucinated, make_request())
    assert any("CTR" in issue for issue in issues)


def test_sanity_flags_phase_days_mismatch() -> None:
    """阶段天数之和 ≠ 周期 → 拦截。"""
    payload = valid_payload()
    payload["phases"] = [{"name": "全程", "days": 30, "budget_ratio": 1.0, "budget": 10000}]
    strategy = StrategySchema.model_validate(payload)
    issues = sanity_check(strategy, make_request())
    assert any("阶段天数" in issue for issue in issues)


def test_sanity_passes_valid_output() -> None:
    """自洽输出不得被误杀。"""
    strategy = StrategySchema.model_validate(valid_payload())
    assert sanity_check(strategy, make_request()) == []


# ---------- 5. 降级 ----------


def test_build_fallback_valid() -> None:
    """规则降级产出合法 StrategySchema 且数值来自表单字段。"""
    fallback = build_fallback(make_request(budget=5000, duration_days=5))
    assert isinstance(fallback, StrategySchema)
    assert fallback.daily_budget == 1000.0  # 5000 / 5
    assert sum(p.days for p in fallback.phases) == 5
    assert abs(sum(p.budget_ratio for p in fallback.phases) - 1.0) < 1e-6
    # 降级结果自身必须通过校验与合理性检查
    _, ok, error = validate(fallback.model_dump_json(), StrategySchema)
    assert ok, error
    assert sanity_check(fallback, make_request(budget=5000, duration_days=5)) == []


# ---------- 6. 100 条回放失败率验收（8.1 量化指标） ----------

REPLAY_SIZE = 100


def _make_valid_output(request: GenerateRequest, cpm: float = 40.0, ctr: float = 0.02) -> str:
    """为请求生成一份自洽的合法输出（模拟模型正确行为）。"""
    budget = float(request.budget)
    duration = request.duration_days
    impressions = int(budget / cpm * 1000)
    return json.dumps(
        {
            "platform": request.platform,
            "budget": budget,
            "duration_days": duration,
            "audience": request.audience,
            "goal": request.goal,
            "constraints": request.constraints,
            "daily_budget": round(budget / duration, 2),
            "phases": [
                {"name": "预热期", "days": max(1, duration // 5), "budget_ratio": 0.2, "budget": round(budget * 0.2, 2)},
                {"name": "放量期", "days": max(1, duration - 2 * max(1, duration // 5)), "budget_ratio": 0.5, "budget": round(budget * 0.5, 2)},
                {"name": "收尾期", "days": max(1, duration // 5), "budget_ratio": 0.3, "budget": round(budget * 0.3, 2)},
            ],
            "ad_copies": [{"title": "限时福利", "body": "专属优惠", "cta": "立即抢购"}],
            "bid_suggestion": {"mode": "oCPM", "suggested_bid": round(budget / duration / 100, 2)},
            "performance_estimate": {"impressions_est": impressions, "ctr_est": ctr, "cpc_est": 1.2},
        },
        ensure_ascii=False,
    )


def _build_replay_corpus() -> list[dict]:
    """构造 100 条回放用例：覆盖 8.1 的全部失败形态 + 重试行为。

    分布（按第 7 章真实失败样本 + 指南四种失败类型设计）：
    - 62 干净合法（首轮即过）
    - 8 markdown 包裹 / 6 多余文字 / 6 数字字符串 / 5 缺 bid_suggestion
      / 3 缺 performance_estimate / 2 缺 phases / 2 缺 ad_copies / 1 constraints 类型错误
      （全部经清洗或修复后首轮即过）
    - 3 截断（首轮失败 → 重试 1 次成功）
    - 2 数值幻觉（首轮被 sanity 拦截 → 重试 2 次成功）
    """
    corpus: list[dict] = []
    requests = [
        make_request(platform="douyin", budget=10000, duration_days=10),
        make_request(platform="wechat", budget=5000, duration_days=7),
        make_request(platform="weibo", budget=8000, duration_days=14),
        make_request(platform="xiaohongshu", budget=20000, duration_days=30),
    ]

    def add(name: str, outputs: list[str], request: GenerateRequest, mode: str) -> None:
        corpus.append({"name": name, "request": request, "outputs": outputs, "mode": mode})

    # 干净合法 62 条
    for i in range(62):
        req = requests[i % len(requests)]
        add(f"clean-{i}", [_make_valid_output(req)], req, "clean")

    # markdown 包裹 8 条
    for i in range(8):
        req = requests[i % len(requests)]
        valid = _make_valid_output(req)
        add(f"markdown-{i}", [f"```json\n{valid}\n```"], req, "markdown")

    # 多余文字 6 条
    for i in range(6):
        req = requests[i % len(requests)]
        valid = _make_valid_output(req)
        add(f"prose-{i}", [f"好的，这是策略：\n{valid}\n希望对你有帮助"], req, "prose")

    # 数字字符串 6 条
    for i in range(6):
        req = requests[i % len(requests)]
        data = json.loads(_make_valid_output(req))
        data["budget"] = str(data["budget"])
        data["daily_budget"] = str(data["daily_budget"])
        add(f"numeric-string-{i}", [json.dumps(data)], req, "numeric_string")

    # 缺 bid_suggestion 5 条
    for i in range(5):
        req = requests[i % len(requests)]
        data = json.loads(_make_valid_output(req))
        del data["bid_suggestion"]
        add(f"missing-bid-{i}", [json.dumps(data)], req, "missing_field")

    # 缺 performance_estimate 3 条
    for i in range(3):
        req = requests[i % len(requests)]
        data = json.loads(_make_valid_output(req))
        del data["performance_estimate"]
        add(f"missing-perf-{i}", [json.dumps(data)], req, "missing_field")

    # 缺 phases 2 条 / 缺 ad_copies 2 条
    for i in range(2):
        req = requests[i % len(requests)]
        data = json.loads(_make_valid_output(req))
        del data["phases"]
        add(f"missing-phases-{i}", [json.dumps(data)], req, "missing_field")
        data2 = json.loads(_make_valid_output(req))
        del data2["ad_copies"]
        add(f"missing-copies-{i}", [json.dumps(data2)], req, "missing_field")

    # constraints 类型错误 1 条
    req = requests[0]
    data = json.loads(_make_valid_output(req))
    data["constraints"] = {"note": "仅工作日投放"}
    add("constraints-type", [json.dumps(data)], req, "type_error")

    # 截断 3 条：首轮失败，重试 1 次成功
    for i in range(3):
        req = requests[i % len(requests)]
        truncated = _make_valid_output(req)[:60]
        add(f"truncated-{i}", [truncated, _make_valid_output(req)], req, "truncated")

    # 数值幻觉 2 条：首轮被 sanity 拦截，重试 2 次成功
    for i in range(2):
        req = requests[i % len(requests)]
        data = json.loads(_make_valid_output(req))
        data["performance_estimate"]["impressions_est"] = 50_000_000
        add(
            f"hallucinated-{i}",
            [json.dumps(data), json.dumps(data), _make_valid_output(req)],
            req,
            "hallucination",
        )

    assert len(corpus) == REPLAY_SIZE, f"回放语料应为 {REPLAY_SIZE} 条，实际 {len(corpus)}"
    return corpus


def _simulate_pipeline(case: dict) -> tuple[bool, int, str]:
    """模拟 Agent 的输出校验回路（首轮 + 最多 3 次重试）。

    Returns:
        (success, attempts_used, failure_mode)
    """
    request: GenerateRequest = case["request"]
    for attempt, output in enumerate(case["outputs"][:4], start=1):
        parsed, ok, _ = validate(output, StrategySchema, repairer=repair_strategy)
        if ok and parsed is not None:
            if not sanity_check(parsed, request):
                return True, attempt, case["mode"]
    return False, len(case["outputs"][:4]), case["mode"]


def test_replay_failure_rate_below_1_percent() -> None:
    """100 条回放：重试 3 次后失败率必须 <1%（8.1 量化验收）。"""
    corpus = _build_replay_corpus()

    first_pass_failures = 0
    final_failures = 0
    retry_saved = 0
    mode_stats: dict[str, dict[str, int]] = {}

    for case in corpus:
        success, attempts, mode = _simulate_pipeline(case)
        stats = mode_stats.setdefault(mode, {"total": 0, "first_pass_fail": 0, "final_fail": 0})
        stats["total"] += 1
        if not success:
            final_failures += 1
            stats["final_fail"] += 1
        else:
            if attempts > 1:
                retry_saved += 1
                first_pass_failures += 1
                stats["first_pass_fail"] += 1

    failure_rate = final_failures / len(corpus)

    # 产出报告（8.1：输出 failure_rate_report.md）
    report = _render_report(corpus, mode_stats, first_pass_failures, retry_saved, final_failures)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")

    assert failure_rate < 0.01, (
        f"重试后失败率 {failure_rate:.2%} 未达到 <1% 目标，失败用例："
        f"{[c['name'] for c in corpus if not _simulate_pipeline(c)[0]]}"
    )


def _render_report(
    corpus: list[dict],
    mode_stats: dict[str, dict[str, int]],
    first_pass_failures: int,
    retry_saved: int,
    final_failures: int,
) -> str:
    """渲染失败率报告 Markdown。"""
    total = len(corpus)
    first_pass_rate = first_pass_failures / total
    final_rate = final_failures / total

    rows = "\n".join(
        f"| {mode} | {stats['total']} | {stats['first_pass_fail']} | {stats['final_fail']} |"
        for mode, stats in sorted(mode_stats.items())
    )
    verdict = "✅ 通过" if final_rate < 0.01 else "❌ 未达标"

    return f"""# 结构化输出失败率报告（开发指南 8.1 量化验收）

- 生成时间：{date.today().isoformat()}（由 `tests/test_guardrails.py` 回放自动生成）
- 样本量：{total} 条（覆盖 8.1 四种失败类型 + 第 7 章真实失败样本形态）
- 验收标准：重试 3 次后失败率 < 1%

## 总体指标

| 指标 | 数值 | 说明 |
| :--- | :--- | :--- |
| 首轮失败数 | {first_pass_failures} / {total}（{first_pass_rate:.1%}） | 经清洗/修复后首轮即过的比例 |
| 重试救回数 | {retry_saved} | 首轮失败、重试后成功 |
| **重试后失败率** | **{final_rate:.2%}** | 目标 <1% |
| 结论 | {verdict} | — |

## 分类统计

| 失败形态 | 样本数 | 首轮失败 | 最终失败 |
| :--- | :--- | :--- | :--- |
{rows}

## 防线说明（对应 8.1 四级+方案）

1. **Prompt 强约束 + few-shot**：`core/prompt.py` v3/v3.1（JSON 骨架示例）；
2. **代码清洗**：`strip_markdown` / `extract_json_object`（markdown 包裹、多余文字）；
   2.5 **字段修复**：`repair_strategy`（缺嵌套字段补全、数字字符串强转、类型纠正）；
3. **校验重试**：错误回灌 `finalize_with_feedback`，最多 3 次；
   3.5 **合理性校验**：`sanity_check`（数值幻觉：CPM/CTR/预算一致性）；
4. **降级兜底**：`build_fallback` 规则模板，保证前端永远有可用结果。

## 真实世界基线（第 7 章观察）

- 2026-10-29 真实请求 1 条：首轮缺 `bid_suggestion` 嵌套字段 + `constraints`
  类型错误，3 次重试未救回 → 降级成功（当时失败率 100%）。
- 本报告的回放语料即按该真实样本形态构造；当前方案下同类样本首轮即可被
  `repair_strategy` 修复。
"""
