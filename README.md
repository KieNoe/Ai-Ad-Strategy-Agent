# 智能广告投放策略生成与执行 Agent

通过自然语言描述投放目标，由 AI Agent 规划并生成结构化广告投放策略（JSON Schema），用户确认后在模拟广告平台执行。

## 文档导航（AI 阅读指南）

本部分旨在帮助 AI 工具或开发者快速理解项目文档结构。请根据当前任务优先阅读相关文档。

### 📌 需求与产品

- [产品需求文档 (PRD)](docs/01-requirements/PRD.md) — 业务目标、用户角色、功能流程、验收标准。
- [前端交互设计](docs/01-requirements/UI-interaction.md) — 页面流转、关键组件说明。

### 🏗️ 架构与核心设计

- [系统架构与技术选型](docs/02-architecture/system-architecture.md) — 架构图、技术栈对比（含 Agent 框架选型）。
- [Agent 系统设计](docs/02-architecture/agent-design.md) — Planning/Tool/Memory 设计、决策逻辑、工具调用链路。
- [RAG 知识库构建](docs/02-architecture/rag-knowledge-base.md) — 业务知识库搭建、切片策略、混合检索、评估方法。
- [数据库设计](docs/02-architecture/database-schema.md) — ER 图、表结构（策略表、日志表、记忆数据表）。

### 🔌 接口文档

- [后端 API 文档](docs/03-api/backend-api.yaml) — RESTful API 定义（OpenAPI 格式）。
- [广告平台 API 说明](docs/03-api/ad-platform-api.md) — 第三方广告平台接口（如 Meta/Google Ads API）。

### 🤖 AI 提示词模板

- [AI 编程提示词](docs/04-prompts/coding-prompts.md) — 给 Copilot/Cursor 的指令归档。
- [Agent 提示词](docs/04-prompts/agent-prompts.md) — 系统提示词、技能提示词、异常处理提示词。

### 🧪 测试与评估

- [测试用例](docs/05-testing/test-cases.md) — 功能测试 + Agent 边界 case、幻觉测试、JSON 解析失败率统计。
- [模型评估](docs/05-testing/model-evaluation.md) — 模型效果、延迟、Token 成本对比与优化记录。

### 🚀 部署与运维

- [部署指南](docs/06-deployment/deployment-guide.md) — Docker、CI/CD、环境变量配置。
- [监控方案](docs/06-deployment/monitoring.md) — Token 消耗、API 延迟、Agent 失败率监控与告警。

### 📊 复盘与影响力

- [技术复盘报告](docs/07-retrospective/technical-review.md) — 踩坑记录、稳定性攻坚（如 JSON 解析失败率从 10% 降至 1%）。
- [业务收益量化](docs/07-retrospective/business-impact.md) — 数据证明（如“策略生成时间从 2 小时缩短到 5 分钟”）。
- [技术博客大纲](docs/07-retrospective/blog-outline.md) — 可对外分享的系列文章计划。

> **💡 AI 阅读建议**：
> 
> - 若需修改 Agent 逻辑，请先阅读 [`agent-design.md`](docs/02-architecture/agent-design.md) 和 [`agent-prompts.md`](docs/04-prompts/agent-prompts.md)。
> - 若需调整知识库，请阅读 [`rag-knowledge-base.md`](docs/02-architecture/rag-knowledge-base.md)。
> - 若需开发新功能，请从 [`PRD.md`](docs/01-requirements/PRD.md) 开始。
