from pydantic import BaseModel, ConfigDict


class TaskRead(BaseModel):
    """任务步骤读取 DTO：SSE 结束后供前端回看 Agent 执行链。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    step_name: str
    tool_name: str | None = None
    input_json: dict | None = None
    output_json: dict | None = None
    latency_ms: int | None = None
    status: str
