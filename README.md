# 智能广告投放策略生成与执行 Agent

> 通过结构化表单描述投放目标（平台、预算、周期、受众、营销目标），由手写 AI Agent 自动规划并生成符合 JSON Schema 的广告投放策略，经用户确认后在**模拟广告平台**中执行。

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.148-009688.svg?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-7-3178C6.svg?logo=typescript&logoColor=white)
![Tests](https://img.shields.io/badge/tests-backend%2072%20%7C%20frontend%2014-2ea44f.svg)

## 功能特性

- **自然语言目标 → 结构化策略**：输入平台、预算、周期、受众、目标与约束，Agent 输出含预算阶段拆分、多版本文案、出价建议与效果预估的 `StrategySchema` JSON。
- **手写 Agent 循环（不依赖 LangChain）**：`Planning → Tool Use（5 个工具）→ Memory → 结构化输出 → Guardrails`，流程透明、可单测、易讲解。
- **SSE 流式思考过程**：前端实时展示规划理由、工具调用、重试/降级日志与最终策略。
- **结构化输出稳定性攻坚**：Prompt 强约束 + 代码清洗 + 字段修复 + 错误回灌重试 + 数值合理性校验 + 规则模板降级；100 条回放重试后失败率 **0.00%**（目标 <1%）。
- **RAG 政策知识库**：文档抓取（遵守 robots.txt）→ 清洗切片 → BGE-small-zh 嵌入 → ChromaDB → BM25 + 向量混合检索；检索结果注入提示词并支持来源引用；12 条标注查询 Recall@5 **100%**。
- **模拟投放闭环**：一键在 Mock 广告平台执行策略，返回确定性的曝光/点击/消耗并落库，形成「生成 → 执行 → 历史复盘」闭环。
- **完整工程化**：JWT 认证、Alembic 迁移、Docker 多阶段构建、生产 Compose、GitHub Actions CI（lint + test + 镜像构建）。

## 技术栈

| 层 | 技术 |
| :--- | :--- |
| 前端 | React 19 + TypeScript 7 + Vite 8 + Ant Design 6 + Zustand 5 + React Router 7 + axios + Vitest |
| 后端 | Python 3.12（uv 管理）+ FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic + Uvicorn |
| 存储 | MySQL 8（业务数据）+ Redis 7（长期偏好 / RAG 缓存）+ ChromaDB（向量库） |
| AI | DeepSeek API（OpenAI 兼容 SDK，JSON 模式）+ BGE-small-zh-v1.5 嵌入 |
| 部署 | Docker + Docker Compose + GitHub Actions |

## 快速开始

### 前置要求

- Docker ≥ 24 与 Docker Compose v2
- Python ≥ 3.12 与 [uv](https://docs.astral.sh/uv/)
- Node.js ≥ 20 与 pnpm ≥ 9
- DeepSeek API Key（`DEEPSEEK_API_KEY`）

### 本地开发

```bash
# 1. 配置环境变量（本地直连宿主机映射端口；容器内互通地址见 .env.example）
cp .env.example .env
# 编辑 .env：填入 DEEPSEEK_API_KEY；本地开发将 MYSQL_HOST / CHROMA_HOST 改为 localhost，
# CHROMA_PORT 改为 8001，REDIS_URL 改为 redis://localhost:6379/0

# 2. 启动中间件（MySQL / Redis / Chroma）
docker compose up -d

# 3. 启动后端（数据库迁移 + 热更新服务）
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# 4. 启动前端（另开终端）
cd frontend
pnpm install
pnpm dev        # http://localhost:5173，/api 代理到 8000
```

- 后端接口文档（Swagger）：http://localhost:8000/docs
- 健康检查：`curl http://localhost:8000/health` → `{"status":"ok"}`
- 前端页面：登录/注册 → 策略生成（`/`）→ 历史记录（`/history`）→ 知识库（`/knowledge`）

### 生产 Compose

```bash
docker compose -f docker-compose.prod.yml up -d --build
# 浏览器访问 http://localhost:${FRONTEND_PORT:-80}
```

包含 `frontend`（nginx 反代 `/api`）、`backend`（启动自动迁移）、`mysql`、`redis`、`chroma` 五个服务，数据与会话均通过 `.env` 配置。详见 [部署指南](docs/06-deployment/deployment-guide.md)。

> 当前状态说明：生产镜像构建与本机 `docker-compose.prod.yml` 运行验证、推送后 GitHub Actions 全绿仍待完成；核心功能已通过 72 个后端测试与 14 个前端测试验证。

## API 概览

统一响应格式 `{ "code": 0, "data": ..., "msg": "ok" }`；除注册/登录/健康检查外均需 `Authorization: Bearer <JWT>`。完整定义见 [OpenAPI 文档](docs/03-api/backend-api.yaml) 与本地 `/docs`。

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| POST | `/api/v1/auth/register` | 注册并返回 JWT |
| POST | `/api/v1/auth/login` | 登录并返回 JWT |
| POST | `/api/v1/strategies/generate` | SSE 流式生成策略（`log` / `task` / `result` / `error` 事件） |
| POST | `/api/v1/strategies/{id}/execute` | 在模拟广告平台执行投放（不可重复执行） |
| GET | `/api/v1/strategies` | 历史策略列表（分页） |
| GET | `/api/v1/strategies/{id}` | 策略详情（含任务链与执行结果） |
| POST | `/api/v1/knowledge/ingest` | 抓取公开政策页并入库（切片 + 嵌入） |
| GET | `/api/v1/knowledge/search` | 知识库混合检索（支持 `platform` 过滤） |
| GET | `/health` | 健康检查 |

## 测试

```bash
# 后端：72 例（非 RAG 57 例 + RAG 15 例）；无外网环境必须加 HF_HUB_OFFLINE=1
cd backend
HF_HUB_OFFLINE=1 uv run pytest
HF_HUB_OFFLINE=1 uv run pytest -m "not rag" -q   # 仅跑非 RAG 用例
uv run ruff check .

# 前端：14 例 + lint + 构建
cd frontend
pnpm test
pnpm lint
pnpm build
```

> 说明：自动化测试统一使用 FakeLLM 隔离 DeepSeek 调用；真实 API 冒烟需启动服务后执行。RAG 测试需要 Docker 中间件与本地 BGE 模型缓存（首次使用需联网下载）。

## 项目结构

```text
Ai-Ad-Strategy-Agent/
├── LICENSE
├── README.md
├── docker-compose.yml            # 开发中间件（MySQL / Redis / Chroma）
├── docker-compose.prod.yml       # 生产全栈编排（5 服务）
├── .github/workflows/ci.yml      # 4 job CI：后端核心 / RAG / 前端 / 镜像构建
├── backend/
│   ├── pyproject.toml
│   ├── alembic/                  # 数据库迁移（init + tasks token 列）
│   ├── app/
│   │   ├── main.py               # FastAPI 入口与统一异常处理
│   │   ├── config.py             # pydantic-settings 环境变量配置
│   │   ├── api/                  # auth / strategy / knowledge 路由
│   │   ├── core/                 # agent 主循环、llm、prompt、tools、memory、guardrails
│   │   ├── rag/                  # ingest / embedder / store / retriever / evaluator
│   │   ├── models/               # SQLAlchemy 2 模型（6 张表）
│   │   ├── schemas/              # Pydantic DTO
│   │   └── mock_ad_platform/     # 模拟广告平台
│   └── tests/                    # 72 例测试 + 政策语料/标注集/幻觉用例
├── frontend/
│   └── src/
│       ├── pages/                # StrategyGenerate / History / Knowledge / Login / Register
│       ├── components/           # ConfigForm / StreamLog / StrategyResult / RequireAuth
│       ├── api/                  # client / strategy / auth / knowledge / types
│       ├── store/                # Zustand 状态管理
│       └── utils/                # sse 解析 / 格式化 / 标签
└── docs/                         # 产品、架构、API、测试、部署、复盘文档（17 篇）
```

## 核心指标

| 指标 | 结果 | 说明 |
| :--- | :--- | :--- |
| 结构化输出失败率 | 0.00%（100 条回放，目标 <1%） | 见 [失败率报告](docs/05-testing/failure-rate-report.md) |
| 幻觉/边界用例 | 9 / 9 按预期 | 请求层拒绝 + 数值合理性拦截 |
| RAG Recall@5 / MRR | 100% / 1.000（12 条标注查询） | 基于夹具政策语料，见 [RAG 评估报告](docs/05-testing/rag-evaluation-report.md) |
| 自动化测试 | 后端 72 + 前端 14 全过 | 2026-12-14 实测 |

## 文档导航

### 需求与产品

- [产品需求文档 (PRD)](docs/01-requirements/PRD.md) — 业务目标、用户角色、功能流程、验收标准。
- [前端交互设计](docs/01-requirements/UI-interaction.md) — 页面流转、关键组件说明。

### 架构与核心设计

- [系统架构与技术选型](docs/02-architecture/system-architecture.md) — 架构图、技术栈对比（含 Agent 框架选型）。
- [Agent 系统设计](docs/02-architecture/agent-design.md) — Planning / Tool / Memory 设计、决策逻辑、工具调用链路。
- [RAG 知识库构建](docs/02-architecture/rag-knowledge-base.md) — 知识库搭建、切片策略、混合检索、评估方法。
- [数据库设计](docs/02-architecture/database-schema.md) — ER 图与表结构。

### 接口文档

- [后端 API 文档](docs/03-api/backend-api.yaml) — OpenAPI 规范。
- [广告平台 API 说明](docs/03-api/ad-platform-api.md) — 模拟广告平台契约、模拟算法与真实平台适配思路。

### 提示词模板

- [Agent 提示词](docs/04-prompts/agent-prompts.md) — 当前 v3.1 提示词全文、版本演进与修改清单。
- [AI 编程提示词](docs/04-prompts/coding-prompts.md) — 开发过程指令归档。

### 测试与评估

- [测试用例与策略](docs/05-testing/test-cases.md) — 测试分层、72 + 14 用例清单与验收对照。
- [模型评估](docs/05-testing/model-evaluation.md) — 模型配置、已观测结果与待实测对比项。
- [结构化输出失败率报告](docs/05-testing/failure-rate-report.md) — 100 条回放验收结果。
- [RAG 检索评估报告](docs/05-testing/rag-evaluation-report.md) — Recall@5 与 MRR 逐条结果。

### 部署与运维

- [部署指南](docs/06-deployment/deployment-guide.md) — 本地/生产启动方式、镜像说明与已知待办。
- [监控方案](docs/06-deployment/monitoring.md) — 已落库指标、查询示例与后续建设。

### 复盘与影响力

- [技术复盘报告](docs/07-retrospective/technical-review.md) — 里程碑进度、踩坑与修正记录、AI 协作采纳率。
- [业务收益量化](docs/07-retrospective/business-impact.md) — 已实测技术指标与带假设说明的业务收益估算模型。
- [技术博客大纲](docs/07-retrospective/blog-outline.md) — 6 篇系列技术文章规划。

## License

本项目基于 [MIT License](LICENSE) 开源。
