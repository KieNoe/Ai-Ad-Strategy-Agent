"""模拟广告平台 API：根据策略生成确定性的模拟投放结果（开发指南 1.4）。

> 第 6 里程碑将补充更真实的投放曲线；当前为最小可用的模拟实现。
> 随机数以策略 id 为种子，保证同一策略重复执行结果可复现（便于测试）。
"""

import random
import time

from app.models.strategy import Strategy


def execute_campaign(strategy: Strategy) -> dict:
    """在模拟平台创建推广计划并返回首轮模拟数据。

    Args:
        strategy: 已生成的策略（预算/平台/受众等）。

    Returns:
        可直接构造 `ExecutionResult` 的字段字典。
    """
    rng = random.Random(strategy.id)
    budget = float(strategy.budget)

    impressions = int(budget * 10)  # CPM=100 元：每元 10 次曝光
    ctr = 0.015 + rng.random() * 0.02  # 1.5% ~ 3.5%
    clicks = int(impressions * ctr)
    cpc = 0.8 + rng.random() * 0.6  # 0.8 ~ 1.4 元
    cost = min(budget, round(clicks * cpc, 2))

    return {
        "mock_campaign_id": f"mock_{strategy.id}_{int(time.time())}",
        "impressions": impressions,
        "clicks": clicks,
        "cost": cost,
        "status": "running",
    }
