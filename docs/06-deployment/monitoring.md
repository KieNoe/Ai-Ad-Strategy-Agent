# 监控方案

> 对应《AI Coding 开发指南》第 11 章（运维）与 8.3（性能与成本）。
> 当前为 MVP 阶段的可观测性设计：数据已落库，可视化与告警为后续迭代。

## 1. 已采集的指标（全部落库，可查）

| 指标 | 位置 | 说明 |
| :--- | :--- | :--- |
| 步骤耗时 | `tasks.latency_ms` | 每个 Agent 步骤（含 llm_plan/llm_finalize）的耗时 |
| Token 用量 | `tasks.prompt_tokens` / `tasks.completion_tokens` | 每次 LLM 调用的输入/输出 token（8.3） |
| 策略状态 | `strategies.status` | draft / confirmed / executed / failed |
| 结构化输出失败 | SSE `event: log` 的重试/降级日志 + `failure-rate-report.md` | 8.1 的量化验收报告 |
| RAG 检索质量 | `rag-evaluation-report.md` | Recall@5 / MRR（9.3） |
| 模拟投放结果 | `execution_results` | 曝光/点击/消耗 |

查询示例：

```sql
-- 单次策略生成的 Token 成本
SELECT strategy_id, SUM(prompt_tokens) AS prompt, SUM(completion_tokens) AS completion
FROM tasks GROUP BY strategy_id ORDER BY strategy_id DESC LIMIT 10;

-- 慢步骤 Top10
SELECT step_name, AVG(latency_ms) AS avg_ms FROM tasks GROUP BY step_name ORDER BY avg_ms DESC;
```

## 2. 容器健康检查

- backend：Dockerfile HEALTHCHECK 每 30s 探活 `/health`
- mysql：compose healthcheck（mysqladmin ping），backend `depends_on: condition: service_healthy`

## 3. 待建设的监控（后续迭代）

- [ ] Prometheus + Grafana：暴露 `/metrics`（FastAPI + instrumentator），看板覆盖 QPS、P95 延迟、Token 日耗
- [ ] 告警规则：`/health` 连续失败、DeepSeek 5xx 比例、降级率（fallback 触发频次）超阈值
- [ ] 日志聚合：uvicorn 日志 + SSE 事件结构化输出（JSON logging）收集到 Loki/ES
- [ ] 成本看板：按天统计 token 消耗与费用估算（deepseek-chat 定价）
