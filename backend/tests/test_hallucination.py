"""幻觉与边界 Case 测试（开发指南 8.2）。

加载 tests/fixtures/hallucination_test_cases.yaml：
- expect=reject：请求本身必须被 Pydantic 拦截（对应 API 层 422）；
- expect=ok + hallucinated_strategy：sanity_check 必须命中预期问题；
- expect=ok + sanity_expect=[]：合法输出不得被误杀。
"""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.core.guardrails import sanity_check
from app.core.schemas import StrategySchema
from app.schemas.strategy import GenerateRequest

FIXTURE = Path(__file__).parent / "fixtures" / "hallucination_test_cases.yaml"


def load_cases() -> list[dict]:
    """读取用例集。"""
    with FIXTURE.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["cases"]


CASES = load_cases()


@pytest.mark.parametrize(
    "case",
    CASES,
    ids=[case["name"] for case in CASES],
)
def test_hallucination_case(case: dict) -> None:
    """执行单个边界用例。"""
    request_data = case["request"]

    if case["expect"] == "reject":
        # 请求层必须拒绝（API 层会转换为 422）
        with pytest.raises(ValidationError):
            GenerateRequest(**request_data)
        return

    # expect=ok：请求合法
    request = GenerateRequest(**request_data)

    if "hallucinated_strategy" not in case:
        return

    strategy = StrategySchema.model_validate(case["hallucinated_strategy"])
    issues = sanity_check(strategy, request)
    for keyword in case["sanity_expect"]:
        assert any(
            keyword in issue for issue in issues
        ), f"用例「{case['name']}」应拦截包含「{keyword}」的问题，实际 issues={issues}"

    # 合法输出（sanity_expect 为空）不得被误杀
    if not case["sanity_expect"]:
        assert issues == [], f"用例「{case['name']}」不应被拦截，实际 issues={issues}"
