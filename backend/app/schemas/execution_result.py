from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ExecutionResultRead(BaseModel):
    """模拟投放结果读取 DTO。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy_id: int
    mock_campaign_id: str
    impressions: int
    clicks: int
    cost: Decimal
    status: str
