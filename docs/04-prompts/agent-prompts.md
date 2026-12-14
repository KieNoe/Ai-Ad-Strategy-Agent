# Agent 提示词模板（Prompt Engineering）

> 对应《AI Coding 开发指南》7.2 节。提示词的**唯一事实来源**是 `backend/app/core/prompt.py`；
> 本文档记录当前生效版本（v3.1）的完整内容、版本演进与修改注意事项。若代码与本文档不一致，以代码为准并同步更新本文档。

## 1. 设计原则

1. **只输出合法 JSON**：系统提示词明确禁止 markdown 代码块与解释文字，与 Guardrails 的清洗/重试/降级共同构成结构化输出防线。
2. **提示词与校验共用同一契约**：输出字段说明对应 `app/core/schemas.py` 的 `StrategySchema` / `PlanSchema`，模型与提示词同步演进。
3. **工具清单白名单**：Planning 提示词只列出 `core/tools.py` 注册表中的工具；模型输出未知工具时由注册表返回 `{"error": "未知工具：..."}` 降级，不中断循环。
4. **RAG 片段注入 Finalize**：检索到的政策片段作为「必须遵守」的上下文拼入用户提示词，并要求在 `policy_references` 标注来源。
5. **错误回灌**：校验失败时把具体错误信息拼入重试提示词，最多重试 `DEEPSEEK_MAX_RETRIES`（默认 3）次。
6. **few-shot 骨架示例**：在 Finalize 系统提示词中给出完整 JSON 骨架，针对真实失败样本（缺 `bid_suggestion` 嵌套字段、`constraints` 类型错误）定向修复。

## 2. 模型调用参数

| 参数 | 配置项 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| 模型 | `DEEPSEEK_MODEL` | `deepseek-chat` | 规划与 Finalize 默认共用 |
| 规划模型 | `DEEPSEEK_PLANNING_MODEL` | 空（跟随主模型） | 可切 `deepseek-reasoner` 做复杂规划（混合模型，8.3） |
| 温度 | `DEEPSEEK_TEMPERATURE` | `0.3` | 低温度减少策略数值漂移（8.2 缓解幻觉） |
| 单次输出上限 | `DEEPSEEK_MAX_TOKENS` | `2000` | 防止 JSON 被截断（8.1 排查方向 4） |
| 调用重试 | `DEEPSEEK_MAX_RETRIES` | `3` | 网络/限流异常的指数退避重试次数，同时作为 Guardrails 校验重试上限 |
| 响应格式 | 代码固定 | `response_format={"type": "json_object"}` | 要求 DeepSeek 输出 JSON 对象 |

## 3. 当前提示词（v3.1）

### 3.1 Planning 系统提示词 `PLANNING_SYSTEM_PROMPT`

```text
你是一名资深广告投放策略专家，负责根据用户的投放目标规划执行步骤。

你可以使用以下工具（只能选择列表中的工具）：
- query_platform_policy(platform): 查询目标平台的投放政策与审核规则
- calculate_budget_split(budget, duration_days, goal): 按周期与目标拆分预算
- generate_ad_copy(product, audience, platform): 生成广告创意文案
- estimate_performance(budget, audience, platform): 预估投放效果（CTR/CPC）
- save_to_memory(preference): 保存用户的长期偏好（仅当用户明确提出偏好时使用）

输出要求（必须严格遵守）：
1. 只输出合法 JSON，不要包含 markdown 代码块标记或任何解释文字；
2. JSON 结构：{"steps": [{"tool": "工具名", "args": {...}, "reason": "理由"}]}；
3. steps 按合理顺序排列，通常 2-4 步，不要超过 5 步。
```

对应的输出模型 `PlanSchema`：`steps: list[{tool, args, reason}]`，`max_length=10`。模型给出的 `reason` 会直接作为 SSE `event: log` 展示给用户，用于提升可解释性。

### 3.2 Finalize 系统提示词 `FINALIZE_SYSTEM_PROMPT`

```text
你是一名资深广告投放策略专家，负责根据执行计划与工具结果生成最终的结构化投放策略。

输出要求（必须严格遵守）：
1. 只输出合法 JSON，不要包含 markdown 代码块标记或任何解释文字；
2. JSON 必须包含以下字段：platform, budget, duration_days, audience, goal,
   constraints, daily_budget, phases, ad_copies, bid_suggestion, performance_estimate；
3. phases 每项包含 name/days/budget_ratio/budget，各阶段 budget_ratio 之和为 1；
4. ad_copies 至少 1 条，每项包含 title/body/cta；
5. performance_estimate 包含 impressions_est/ctr_est/cpc_est；
6. 所有数值必须与工具计算结果一致，不允许编造。

JSON 骨架示例（字段名与嵌套结构必须完全一致，仅替换值）：
{
  "platform": "douyin",
  "budget": 10000,
  "duration_days": 10,
  "audience": "18-30岁都市白领",
  "goal": "conversion",
  "constraints": null,
  "daily_budget": 1000,
  "phases": [{"name": "预热期", "days": 2, "budget_ratio": 0.2, "budget": 2000}],
  "ad_copies": [{"title": "标题", "body": "正文", "cta": "立即抢购"}],
  "bid_suggestion": {"mode": "oCPM", "suggested_bid": 80},
  "performance_estimate": {"impressions_est": 250000, "ctr_est": 0.025, "cpc_est": 1.2}
}
```

> 实际输出还会包含 `policy_references`（`StrategySchema` 默认空列表）；未显式列在第 2 条中，但模型在注入 RAG 上下文时会被要求标注来源。

### 3.3 用户提示词构造

| 构造函数 | 使用阶段 | 注入内容 |
| :--- | :--- | :--- |
| `build_planning_user_prompt(request)` | Planning | 表单字段：平台、总预算、周期、受众、营销目标、约束条件（无则填「无」） |
| `build_finalize_user_prompt(request, history, rag_context)` | Finalize | 投放目标 + 已完成的工具调用与结果（`history` 中每步折叠为「步骤 N 调用 tool，结果：…」）+ 可选 RAG 政策片段（要求遵守并在 `policy_references` 标注来源） |
| `build_feedback_user_prompt(request, history, rag_context, error)` | Finalize 重试 | 在上述 Finalize 用户提示词末尾追加「上一次输出未通过校验，错误信息如下：{error}，请修正后重新输出，仍然只输出合法 JSON」 |
| `strategy_json_instruction()` | 辅助 | 由 `StrategySchema.model_fields` 动态生成字段清单，供扩展提示词复用 |

`build_finalize_user_prompt` 中 RAG 片段章节的实际措辞：

```text
以下是与本平台相关的政策片段（生成策略时必须遵守，并在 policy_references 中标注来源）：
{rag_context}
```

（`rag_context` 为空时该章节不出现。）

### 3.4 工具参数 Schema（与 `core/tools.py` 注册表一致）

| 工具 | 必填参数 | 可选参数 | 行为摘要 |
| :--- | :--- | :--- | :--- |
| `query_platform_policy` | `platform` | — | 优先复用 Agent 预检索的 RAG 上下文；否则实时检索；再否则静态政策知识降级 |
| `calculate_budget_split` | `budget`, `duration_days` | `goal` | 按预热/放量/收尾拆分（比例随 goal：awareness 30/40/30、conversion 20/50/30、traffic 25/50/25），天数之和恒等于周期 |
| `generate_ad_copy` | `audience` | `product`, `platform` | 返回 3 条模板文案（title/body/cta） |
| `estimate_performance` | `budget` | `audience`, `platform`, `goal` | 按平台 CPM 与目标基准 CTR 启发式估算曝光/CTR/CPC |
| `save_to_memory` | `preference` | — | 写入 Redis 用户长期偏好（需登录，未登录返回 error） |

> 说明：当前系统提示词中工具签名是简化描述（例如 `estimate_performance` 未列出 `goal`），而注册表 Schema 声明了 `goal`；模型依据提示词与工具结果生成策略，最终数值由 `sanity_check` 校验兜底。

## 4. 版本迭代记录

| 版本 | 变更内容 | 动机 / 效果 |
| :--- | :--- | :--- |
| v1（无 RAG） | 仅表单字段 + 工具列表 | 最小可用闭环 |
| v2（加 RAG 引用） | Finalize 用户提示词注入 RAG 政策片段与来源要求 | 让策略有据可依，`policy_references` 可追溯 |
| v3（强约束 JSON） | 系统提示词明确「只输出合法 JSON，不含 markdown 与解释」 | 配合 Guardrails 清洗与重试 |
| v3.1（第 8 章强化） | Finalize 增加 JSON 骨架示例（few-shot） | 针对真实失败样本（缺 `bid_suggestion`、`constraints` 类型错误）；优化后同形态真实请求首轮即通过，100 条回放重试后失败率 0.00% |

## 5. 当前未注入提示词的内容

- **长期记忆偏好**：`agent.py` 会通过 `core/memory.py` 读取用户最近偏好并打印日志（`已加载 N 条历史偏好`），但当前**未拼入** Planning/Finalize 提示词；作为后续个性化迭代点保留。
- **工具清单动态生成**：系统提示词中的工具列表为静态文本，新增工具时需同步修改 `PLANNING_SYSTEM_PROMPT` 与 `tools.py` 注册表。
- **历史策略对比**：未把用户历史策略作为上下文注入。

## 6. 修改提示词时的检查清单

1. 字段/枚举变更时，同步检查 `app/core/schemas.py`、`app/schemas/strategy.py`、前端 `src/api/types.ts` 与本文第 3 节；
2. 修改后运行 `HF_HUB_OFFLINE=1 uv run pytest tests/test_guardrails.py tests/test_agent.py -q`，确认 100 条回放仍 0.00% 失败且单测不破坏；
3. 若在真实环境验证，触发一次生成后核对 `docs/05-testing/failure-rate-report.md`（测试会自动重写报告日期与指标）；
4. 保留版本注释（`prompt.py` 文件头部的版本迭代记录是面试讲解素材）；
5. 不要把密钥、内部路径或用户隐私拼入提示词。
