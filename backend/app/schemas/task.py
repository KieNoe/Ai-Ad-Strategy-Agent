from pydantic import BaseModel, ConfigDict


class TaskRead(BaseModel):
    """任务步骤读取 DTO：SSE 结束后供前端回看 Agent 执行链。

    `prompt_tokens` / `completion_tokens` 仅 LLM 步骤（llm_plan/llm_finalize）有值（见 8.3）。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    step_name: str
    tool_name: str | None = None
    input_json: dict | None = None
    output_json: dict | None = None
    latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    status: str
