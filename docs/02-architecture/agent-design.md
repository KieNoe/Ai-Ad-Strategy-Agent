# 智能广告投放策略 Agent 系统设计

## 1. 设计概述

### 1.1 架构理念

本项目采用**手写 Agent 循环**（不依赖 LangChain 等封装框架），以讲清 Planning、Tool Use、Memory 的底层逻辑。大模型选用 **DeepSeek**（兼容 OpenAI SDK），通过 SSE 流式返回思考过程与最终结果。

### 1.2 总体流程

```
用户请求 → [1] Planning（生成执行计划）
         → [2] Tool Use Loop（逐步决策并调用工具）
         → [3] Memory（读写短期/长期记忆）
         → [4] 结构化输出（生成符合 JSON Schema 的策略）
         → [5] Guardrails（校验与降级兜底）
```

---

## 2. Planning 设计（规划模块）

### 2.1 职责

接收用户自然语言目标（平台、预算、受众等），结合 RAG 检索到的平台政策，将复杂任务拆解为有序的**执行步骤（Steps）**。

### 2.2 实现机制

- **入口**：`backend/app/core/agent.py` 中的 `run()` 方法调用 `llm.plan()`。
- **提示词工程**：
  - **系统提示词**：设定“广告策略专家”角色，明确可用工具列表及输出格式强约束（仅输出 JSON）。
  - **用户提示词**：模板化拼接表单参数（`platform`, `budget`, `duration_days`, `audience`, `goal`, `constraints`）并注入 RAG 召回的政策片段。
- **输出**：一个包含多个 `step` 的结构化计划，每个 step 指明意图与所需参数。

---

## 3. Tool 设计（工具模块）

### 3.1 工具注册与定义

所有工具在 `backend/app/core/tools.py` 中注册为函数表，每个工具包含明确的签名、docstring 与类型注解。

| 工具名                      | 描述                | 参数                              | 返回         |
| ------------------------ | ----------------- | ------------------------------- | ---------- |
| `query_platform_policy`  | 查询平台投放政策          | `{platform}`                    | 政策摘要       |
| `calculate_budget_split` | 按周期拆分预算           | `{budget, duration_days, goal}` | 分日预算表      |
| `generate_ad_copy`       | 生成广告文案（标题+正文+CTA） | `{product, audience, platform}` | 文案列表       |
| `estimate_performance`   | 预估投放效果            | `{budget, audience, platform}`  | 预估 CTR/CPC |
| `save_to_memory`         | 保存用户偏好到长期记忆       | `{preference}`                  | ok         |

### 3.2 工具调用链路（Tool Use Loop）

1. **读取计划**：Agent 主循环从 `plan.steps` 中按顺序取出当前 step。
2. **决策匹配**：`select_tool(step)` 根据 step 的意图匹配对应的工具函数。
3. **执行工具**：`await tool.execute(step.args)` 执行具体逻辑（可能包含外部 API 调用或规则计算）。
4. **结果归档**：将 `{step, result}` 追加到 `history` 上下文，并通过 `sse_emitter` 向前端推送 `event: log` 日志。
5. **循环控制**：若工具执行失败，触发指数退避重试；重试耗尽则记录异常并进入下一步或终止。

---

## 4. Memory 设计（记忆模块）

### 4.1 短期记忆（会话上下文）

- **存储位置**：进程内的 `history` 列表（仅在当前请求生命周期有效）。
- **内容**：用户原始输入、Planning 结果、每次 Tool 调用的输入输出、RAG 检索摘要。
- **防幻觉机制**：限制上下文长度，只保留最近 N 轮对话，超出部分进行 RAG 摘要压缩。

### 4.2 长期记忆（用户偏好）

- **存储位置**：Redis 7（Key: `user_pref:{user_id}`）。
- **写入**：通过调用 `save_to_memory` 工具，将用户确认过的策略偏好（如“喜欢短视频文案”、“预算倾向保守”）存入 Redis。
- **读取**：在下次请求的 Planning 阶段或提示词拼接时，从 Redis 加载并注入，实现个性化策略生成。

---

## 5. 决策逻辑（Agent 主循环）

### 5.1 核心决策点

1. **模型路由决策**：
   - 简单任务（如文案生成 `generate_ad_copy`）使用 `deepseek-chat`（成本低、速度快）。
   - 复杂规划（如初始计划生成）可切换至 `deepseek-reasoner`（推理能力强）。
2. **工具选择决策**：基于 Planning 输出的 step 描述，通过关键词匹配或 LLM 二次确认选择工具。
3. **输出校验决策**：结构化输出后，由 Guardrails 进行校验，决定是直接返回、重试还是降级。

### 5.2 主循环伪代码

```
async def run(user_input, history, sse_emitter):
    # 1. Planning
    plan = await llm.plan(user_input, tools, history)
    await sse_emitter("log", f"生成计划: {plan}")

    # 2. RAG 增强
    context = await retrieve_rag(user_input)

    # 3. Tool Use Loop
    for step in plan.steps:
        tool = select_tool(step)
        result = await tool.execute(step.args)
        history.append({"step": step, "result": result})
        await sse_emitter("log", f"工具 {tool.name} 返回: {result}")

    # 4. 结构化输出
    raw = await llm.finalize(history, context)

    # 5. Guardrails 校验
    parsed, ok = guardrails.validate(raw, StrategySchema)
    retries = 0
    while not ok and retries < MAX_RETRIES:
        raw = await llm.finalize_with_feedback(history, context, guardrails.error)
        parsed, ok = guardrails.validate(raw, StrategySchema)
        retries += 1

    if not ok:
        parsed = guardrails.fallback(raw)  # 规则降级

    await sse_emitter("result", parsed)
    return parsed
```

---

## 6. 结构化输出与稳定性保障（Guardrails）

为确保解析失败率 **<1%**，系统设计四级防御（详见指南 8.1 节）：

1. **Prompt 强约束**：系统提示词强制要求“只输出 JSON，不含 markdown 标记与任何解释”。
2. **代码清洗**：正则剥离 ` ```json ` 及前后多余文本，提取首个 `{` 到最后一个 `}`。
3. **校验重试**：Pydantic v2 校验失败 → 错误信息回灌模型 → 最多重试 3 次。
4. **降级兜底**：重试耗尽后，基于表单字段机械拼装规则模板返回，保证前端永远有可用结果，失败记录入库。

---

## 7. 接口与数据流契约

- **前端交互**：通过 `POST /api/v1/strategies/generate` 发起请求，使用 `text/event-stream` 接收 SSE 事件流（`event: log` 为过程，`event: result` 为最终 JSON）。
- **核心 Schema**：输出必须符合 `StrategySchema`（含计划、预算分配、创意文案、出价建议），前端 `StrategyResult` 组件负责可视化渲染。
