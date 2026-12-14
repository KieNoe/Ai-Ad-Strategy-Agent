# 模型评估报告

> 对应《AI Coding 开发指南》8.2 / 8.3 节与 PRD 4.2 质量验收。
> 本文档记录 **DeepSeek 模型在本项目中的配置、已获得的真实观测结果，以及仍待实测的对比项**。未实测的指标不填写臆测数值，统一列入第 5 节待办。

## 1. 评估目标

| 维度 | 指标 | 验收目标 | 数据来源 |
| :--- | :--- | :--- | :--- |
| 结构化输出稳定性 | 解析/校验失败率（重试后） | < 1% | `docs/05-testing/failure-rate-report.md` |
| 首轮通过能力 | 首轮校验通过比例 | 越高越好（减少重试 Token） | 100 条回放语料 |
| 抗幻觉能力 | 边界用例拦截率 | 全部拦截或合法通过 | `backend/tests/fixtures/hallucination_test_cases.yaml` |
| RAG 检索质量 | Recall@5、MRR | Recall@5 ≥ 70% | `docs/05-testing/rag-evaluation-report.md` |
| 性能与成本 | 端到端耗时、各步骤耗时、prompt/completion tokens | 完整生成 < 30s（PRD 4.2 目标） | `tasks.latency_ms` / `prompt_tokens` / `completion_tokens` |

## 2. 模型与参数配置

来源：`backend/app/config.py` 与根目录 `.env`。

| 配置项 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容入口，可切换代理/兼容服务 |
| `DEEPSEEK_MODEL` | `deepseek-chat` | 主模型：Finalize 与默认规划 |
| `DEEPSEEK_PLANNING_MODEL` | 空（跟随主模型） | 设为 `deepseek-reasoner` 可让规划阶段走推理模型（8.3 混合模型） |
| `DEEPSEEK_TEMPERATURE` | `0.3` | 低温度降低数值漂移（8.2 缓解幻觉） |
| `DEEPSEEK_MAX_TOKENS` | `2000` | 防止 JSON 截断（8.1 排查方向 4） |
| `DEEPSEEK_MAX_RETRIES` | `3` | 网络退避重试上限；同时是 Guardrails 校验重试次数上限 |
| 响应模式 | `response_format={"type": "json_object"}` | 代码固定，强制 JSON 对象输出 |

网络/限流异常采用指数退避（1s、2s、4s）重试；重试耗尽抛出 `LLMError`，由 API 层将策略标记失败并推送 SSE `error` 事件。

## 3. 已获得的观测结果（有据可查）

### 3.1 真实请求观测（里程碑 3、4，详见 `docs/07-retrospective/technical-review.md` 踩坑 #18、#19、#21）

- **Planning 表现**：真实运行中模型给出 4 步执行计划，且 `reason` 为高质量中文理由，可直接作为 SSE 思考日志展示。
- **第 7 章基线失败样本**：即使开启 `response_format=json_object`，模型首轮输出仍出现
  - 缺失嵌套字段 `bid_suggestion.mode` / `bid_suggestion.suggested_bid`；
  - `constraints` 类型错误；
  - 3 次错误回灌重试均未救回，最终由规则模板降级返回可用结果。
- **第 8 章优化后对比**：加入 JSON 骨架 few-shot、`repair_strategy` 字段修复与 `sanity_check` 数值校验后，**同形态真实请求首轮即通过**（无重试、无降级）；示例为 5000 元 / 7 天 → `daily_budget=714.29`。
- **结论**：模型在强约束提示词 + 代码修复双保险下，可稳定满足 `StrategySchema`；单纯依赖模型自我修正（错误回灌）对嵌套缺字段问题效果有限。

### 3.2 离线回放与自动化指标

| 指标 | 结果 | 报告 |
| :--- | :--- | :--- |
| 100 条回放首轮失败 | 5 / 100（5.0%） | `docs/05-testing/failure-rate-report.md` |
| 重试救回 | 5 | 同上 |
| 重试后最终失败率 | **0.00%**（目标 <1%） | 同上 |
| 幻觉边界用例 | 9 / 9 通过（4 条请求层被 Pydantic 拒绝，3 条幻觉输出被 `sanity_check` 命中预期关键字，1 条合法边界请求正常通过，1 条合法输出不被误杀） | `backend/tests/test_hallucination.py` |
| RAG Recall@5 / MRR | **100.0% / 1.000**（12 条查询，语料为测试夹具中的 12 篇原创政策摘要） | `docs/05-testing/rag-evaluation-report.md` |

> 说明：回放语料是按真实失败形态构造的模拟样本，不依赖实时 DeepSeek 调用；RAG 指标基于夹具语料而非线上抓取的真实政策页，解读时需注意范围。

### 3.3 Token 与耗时采集方式（已落库，尚未汇总成对比表）

每次 LLM 调用（`llm_plan`、`llm_finalize`、重试）都会通过 SSE `task` 事件写入 `tasks` 表：

- `latency_ms`：步骤耗时
- `prompt_tokens` / `completion_tokens`：输入/输出 token（迁移 `ba0ee43f7ca9` 新增列）

示例查询（`docs/06-deployment/monitoring.md` 亦列出）：

```sql
-- 单次策略生成的 Token 用量
SELECT strategy_id, SUM(prompt_tokens) AS prompt, SUM(completion_tokens) AS completion
FROM tasks GROUP BY strategy_id ORDER BY strategy_id DESC LIMIT 10;

-- 各步骤平均耗时
SELECT step_name, AVG(latency_ms) AS avg_ms, COUNT(*) AS runs
FROM tasks GROUP BY step_name ORDER BY avg_ms DESC;
```

## 4. 评估方法

1. **结构化稳定性**：运行 `HF_HUB_OFFLINE=1 uv run pytest tests/test_guardrails.py -q`，自动回放 100 条语料并重写 `docs/05-testing/failure-rate-report.md`。
2. **幻觉拦截**：运行 `HF_HUB_OFFLINE=1 uv run pytest tests/test_hallucination.py -q`，逐条读取 `hallucination_test_cases.yaml`，验证请求层 422 或 `sanity_check` 命中关键字。
3. **RAG 质量**：运行 `HF_HUB_OFFLINE=1 uv run pytest tests/test_rag.py -q`（需 MySQL/Chroma 与本地 BGE 模型），`test_evaluate_recall_at_5_above_target` 断言 Recall@5 ≥ 70%。
4. **真实模型效果**：启动后端后通过前端或 `POST /api/v1/strategies/generate` 触发真实生成，结合 `tasks` 表与策略详情人工检查计划合理性、文案质量、`policy_references` 来源标注、是否触发重试/降级。

## 5. 待实测对比（下一阶段回填）

> 以下表格刻意留空，待启动真实 DeepSeek 后执行多次请求采集，禁止凭经验填数。

### 5.1 deepseek-chat vs deepseek-reasoner

| 场景 | 模型 | 采样次数 | 首轮通过率 | 平均端到端耗时 | 平均 prompt tokens | 平均 completion tokens | 降级率 | 主观质量评价 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 策略生成（Finalize） | deepseek-chat | 待测 | 待测 | 待测 | 待测 | 待测 | 待测 | 待测 |
| 策略规划（Planning） | deepseek-chat | 待测 | — | 待测 | 待测 | 待测 | 待测 | 待测 |
| 策略规划（Planning） | deepseek-reasoner | 待测 | — | 待测 | 待测 | 待测 | 待测 | 待测 |

采集步骤建议：

1. 在 `.env` 设置 `DEEPSEEK_PLANNING_MODEL=deepseek-reasoner` 仅切换规划模型，对比任务链中 `llm_plan` 的耗时与 token；
2. 对同一批请求（覆盖 4 平台 × 3 目标，建议每组合 ≥ 5 次）记录 `tasks` 聚合结果与策略状态；
3. 将结果连同 DeepSeek 官方当期定价换算单次生成成本，回写到本表并同步更新 `docs/07-retrospective/technical-review.md` 待办项。

### 5.2 已知风险与缓解

| 风险 | 现状 | 缓解 |
| :--- | :--- | :--- |
| 嵌套字段缺失 / 类型错误 | 真实样本曾连续 3 次失败 | v3.1 few-shot + `repair_strategy` 修复 + 重试 + 规则降级 |
| 数值幻觉（曝光/CTR 荒谬、篡改预算） | 已由 `sanity_check` 拦截 | 合理性区间校验 + 工具确定性计算注入历史 |
| JSON 被截断 | `max_tokens=2000` 限制输出 | 截断归入首轮失败 → 错误回灌重试 → 降级 |
| 测试依赖真实网络 | 自动化测试统一 FakeLLM mock | 真实模型验证作为独立冒烟步骤人工执行 |
| 无外网时 BGE 加载卡住 | 模型已本地缓存但会校验 Hub | 测试命令固定加 `HF_HUB_OFFLINE=1` |
