"""DeepSeek 封装（开发指南 1.4 core/llm.py）。

- 通过 OpenAI SDK 兼容接入（`base_url` 切换，见第 0 章决策记录）；
- 规划与最终输出均使用 JSON 模式（`response_format=json_object`）；
- 网络/限流错误指数退避重试；SDK 为同步实现，用线程池包装为异步；
- 记录最近一次调用的 token 用量（第 8 章接入 tasks 表统计）。
"""

import asyncio
import json
import logging
from typing import Any

from openai import AsyncOpenAI, OpenAI
from pydantic import ValidationError

from app.config import get_settings
from app.core.prompt import (
    FINALIZE_SYSTEM_PROMPT,
    PLANNING_SYSTEM_PROMPT,
    build_feedback_user_prompt,
    build_finalize_user_prompt,
    build_planning_user_prompt,
)
from app.core.schemas import PlanSchema
from app.schemas.strategy import GenerateRequest

logger = logging.getLogger(__name__)

settings = get_settings()


class LLMError(Exception):
    """LLM 调用或输出解析失败（重试耗尽后抛出）。"""


class DeepSeekLLM:
    """DeepSeek 客户端：plan / finalize / finalize_with_feedback。"""

    def __init__(self) -> None:
        # 同步客户端（SDK 的 chat 主路径），异步客户端预留给流式场景
        self._client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self._async_client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self.model = settings.deepseek_model
        # 8.3 混合模型：规划阶段可用 deepseek-reasoner，留空则与主模型一致
        self.planning_model = settings.deepseek_planning_model or settings.deepseek_model
        self.temperature = settings.deepseek_temperature
        self.max_retries = settings.deepseek_max_retries
        # 8.1 排查方向 4：限制输出长度，降低 JSON 被截断的概率
        self.max_tokens = settings.deepseek_max_tokens
        self.last_usage: dict[str, int] | None = None

    # ---------- 内部：带指数退避的调用 ----------

    async def _chat(self, messages: list[dict[str, str]], model: str | None = None) -> str:
        """调用 chat 接口并返回文本内容；指数退避重试。"""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = await asyncio.to_thread(
                    self._client.chat.completions.create,
                    model=model or self.model,
                    messages=messages,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    response_format={"type": "json_object"},
                )
                if response.usage is not None:
                    self.last_usage = {
                        "prompt_tokens": response.usage.prompt_tokens,
                        "completion_tokens": response.usage.completion_tokens,
                    }
                content = response.choices[0].message.content
                if content is None:
                    raise LLMError("模型返回了空内容")
                return content
            except Exception as exc:  # noqa: BLE001  统一转为退避重试
                last_error = exc
                if attempt >= self.max_retries:
                    break
                delay = 2**attempt
                logger.warning(
                    "LLM 调用失败（第 %d 次），%.0fs 后重试：%s",
                    attempt + 1,
                    delay,
                    exc,
                )
                await asyncio.sleep(delay)
        raise LLMError(f"LLM 调用失败（重试 {self.max_retries} 次后仍失败）：{last_error}")

    # ---------- Planning ----------

    async def plan(
        self,
        request: GenerateRequest,
        history: list[dict[str, Any]] | None = None,
    ) -> PlanSchema:
        """生成执行计划（7.4 伪代码 llm.plan）。"""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": PLANNING_SYSTEM_PROMPT},
            {"role": "user", "content": build_planning_user_prompt(request)},
        ]
        raw = await self._chat(messages, model=self.planning_model)
        try:
            data = json.loads(raw)
            return PlanSchema.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise LLMError(f"计划解析失败：{exc}") from exc

    # ---------- Finalize ----------

    async def finalize(
        self,
        request: GenerateRequest,
        history: list[dict[str, Any]],
        rag_context: str | None = None,
    ) -> str:
        """汇总工具结果，要求模型输出策略 JSON 原文（校验交给 Guardrails）。"""
        messages = [
            {"role": "system", "content": FINALIZE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_finalize_user_prompt(request, history, rag_context),
            },
        ]
        return await self._chat(messages)

    async def finalize_with_feedback(
        self,
        request: GenerateRequest,
        history: list[dict[str, Any]],
        rag_context: str | None,
        error: str,
    ) -> str:
        """校验失败后把错误信息回灌给模型重试（8.1 方案三）。"""
        messages = [
            {"role": "system", "content": FINALIZE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_feedback_user_prompt(
                    request, history, rag_context, error
                ),
            },
        ]
        return await self._chat(messages)
