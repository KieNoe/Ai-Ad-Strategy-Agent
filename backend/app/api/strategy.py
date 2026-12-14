"""策略接口：列表 / 详情 / SSE 流式生成 / 模拟执行（见开发指南 5.2、5.4）。"""

from collections.abc import AsyncGenerator

from fastapi import APIRouter, Query, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core import agent
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.sse import format_sse
from app.deps import CurrentUser, DbSession
from app.mock_ad_platform import api as mock_platform
from app.models import ExecutionResult, Strategy, StrategyStatus, Task
from app.schemas.common import ApiResponse, ok
from app.schemas.execution_result import ExecutionResultRead
from app.schemas.strategy import GenerateRequest, StrategyDetail, StrategyRead

router = APIRouter(prefix="/strategies", tags=["strategies"])

# SSE 响应头：禁用代理缓冲，保证事件实时到达前端
SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.get("", response_model=ApiResponse[list[StrategyRead]])
def list_strategies(
    db: DbSession,
    current_user: CurrentUser,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
) -> ApiResponse[list[StrategyRead]]:
    """历史策略列表：按创建时间倒序分页（5.2）。"""
    stmt = (
        select(Strategy)
        .where(Strategy.user_id == current_user.id)
        .order_by(Strategy.created_at.desc(), Strategy.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    strategies = list(db.scalars(stmt))
    return ok([StrategyRead.model_validate(s) for s in strategies])


@router.get("/{strategy_id}", response_model=ApiResponse[StrategyDetail])
def get_strategy(
    strategy_id: int,
    db: DbSession,
    current_user: CurrentUser,
) -> ApiResponse[StrategyDetail]:
    """策略详情：含 Agent 任务链与模拟投放结果（5.2）。"""
    stmt = (
        select(Strategy)
        .where(Strategy.id == strategy_id, Strategy.user_id == current_user.id)
        .options(
            selectinload(Strategy.tasks),
            selectinload(Strategy.execution_result),
        )
    )
    strategy = db.scalar(stmt)
    if strategy is None:
        raise NotFoundError("策略不存在")
    return ok(StrategyDetail.model_validate(strategy))


@router.post("/{strategy_id}/execute", response_model=ApiResponse[ExecutionResultRead])
def execute_strategy(
    strategy_id: int,
    db: DbSession,
    current_user: CurrentUser,
) -> ApiResponse[ExecutionResultRead]:
    """在模拟广告平台执行投放，返回模拟结果并落库（5.2）。"""
    strategy = db.get(Strategy, strategy_id)
    if strategy is None or strategy.user_id != current_user.id:
        raise NotFoundError("策略不存在")
    if strategy.status is StrategyStatus.FAILED:
        raise BadRequestError("策略生成失败，无法执行")
    if strategy.status is StrategyStatus.EXECUTED and strategy.execution_result:
        raise BadRequestError("该策略已执行过，不能重复执行")

    result = mock_platform.execute_campaign(strategy)
    execution = ExecutionResult(strategy_id=strategy.id, **result)
    strategy.status = StrategyStatus.EXECUTED
    db.add(execution)
    db.commit()
    db.refresh(execution)
    return ok(ExecutionResultRead.model_validate(execution))


@router.post("/generate", status_code=status.HTTP_200_OK)
async def generate_strategy(
    body: GenerateRequest,
    db: DbSession,
    current_user: CurrentUser,
) -> StreamingResponse:
    """SSE 流式生成策略（5.2/5.4）。

    事件协议：`event: log` 思考过程 / `event: task` 工具调用记录 /
    `event: result` 最终策略 JSON / `event: error` 失败信息。
    Agent 主循环见 `app.core.agent.run()`（第 7 章：DeepSeek + 手写循环）。
    """
    goal_text = _compose_goal_text(body)
    strategy = Strategy(
        user_id=current_user.id,
        goal_text=goal_text,
        platform=body.platform,
        budget=body.budget,
        audience=body.audience,
        status=StrategyStatus.DRAFT,
    )
    await run_in_threadpool(_persist_new_strategy, db, strategy)

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            async for event_type, payload in agent.run(
                body, user_id=current_user.id
            ):
                if event_type == "task":
                    await run_in_threadpool(_persist_task, db, strategy.id, payload)
                elif event_type == "result":
                    await run_in_threadpool(
                        _persist_result, db, strategy.id, payload.get("strategy")
                    )
                    payload = {**payload, "strategy_id": strategy.id}
                yield format_sse(event_type, payload)
        except Exception as exc:  # noqa: BLE001  流内异常必须降级为 error 事件
            await run_in_threadpool(_mark_failed, db, strategy.id)
            yield format_sse("error", {"msg": f"策略生成失败：{exc}"})

    return StreamingResponse(
        event_stream(), media_type="text/event-stream", headers=SSE_HEADERS
    )


def _compose_goal_text(body: GenerateRequest) -> str:
    """将结构化请求拼装为自然语言目标（落库 goal_text，便于历史回溯）。"""
    text = (
        f"在{body.platform}平台投放，预算{body.budget}元，周期{body.duration_days}天，"
        f"目标受众：{body.audience}，营销目标：{body.goal}"
    )
    if body.constraints:
        text += f"，约束条件：{body.constraints}"
    return text


def _persist_new_strategy(db, strategy: Strategy) -> None:
    """线程池中落库新策略（DRAFT）。"""
    db.add(strategy)
    db.commit()
    db.refresh(strategy)


def _persist_task(db, strategy_id: int, payload: dict) -> None:
    """线程池中落库 Agent 步骤日志（tasks 表，4.2；token 用量见 8.3）。"""
    db.add(
        Task(
            strategy_id=strategy_id,
            step_name=payload["step_name"],
            tool_name=payload.get("tool_name"),
            input_json=payload.get("input"),
            output_json=payload.get("output"),
            latency_ms=payload.get("latency_ms"),
            prompt_tokens=payload.get("prompt_tokens"),
            completion_tokens=payload.get("completion_tokens"),
            status="success",
        )
    )
    db.commit()


def _persist_result(db, strategy_id: int, strategy_json: dict | None) -> None:
    """线程池中回写最终策略 JSON 到 raw_json。"""
    strategy = db.get(Strategy, strategy_id)
    if strategy is not None:
        strategy.raw_json = strategy_json
        db.commit()


def _mark_failed(db, strategy_id: int) -> None:
    """线程池中将策略标记为 FAILED（降级兜底，见 8.1 方案四）。"""
    strategy = db.get(Strategy, strategy_id)
    if strategy is not None:
        strategy.status = StrategyStatus.FAILED
        db.commit()
