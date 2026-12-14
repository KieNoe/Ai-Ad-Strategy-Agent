# 项目阶段总结报告

> 智能广告投放策略生成与执行 Agent · 最后更新：2026-12-14（基于实际代码与测试核对）

## 1. 项目概述

- **当前阶段**：里程碑 1–5 已全部完成；里程碑 6「执行 + 部署」代码与配置已就位，剩余**本机镜像构建验证 + 推送 main 触发 CI 全绿**两项验收
- **技术栈概览**：
  - 前端：React 19 + TypeScript 7 + Vite 8 + Ant Design 6 + Zustand 5 + React Router 7 + axios + Vitest 5
  - 后端：Python 3.12（uv 管理）+ FastAPI + Pydantic v2 + SQLAlchemy 2 + Uvicorn + PyMySQL
  - 数据库：MySQL 8（业务）+ Redis 7（长期偏好 / RAG 缓存）+ ChromaDB（向量库，RAG 已接入）
  - AI：DeepSeek API（OpenAI 兼容 SDK，`llm.py` 已接线；网络错误指数退避重试、JSON 模式、token 用量统计）；Agent 为手写循环（不依赖 LangChain）
  - RAG：BeautifulSoup 抓取清洗 → 句子边界切片（512 字符 / 50 重叠）→ BGE-small-zh-v1.5 嵌入 → Chroma → BM25 + 向量混合检索
- **阶段目标达成情况**：
  - ✅ **里程碑 1 环境 + 骨架**：docker compose 起 MySQL/Redis/Chroma，`/health` 返回 ok
  - ✅ **里程碑 2 数据 + 接口**：6 张业务表 + 2 个 Alembic 迁移（`5902692f7ad1` 初始化、`ba0ee43f7ca9` tasks 增加 token 字段）；JWT 认证、策略列表/详情/SSE 生成/模拟执行接口；前端全部页面（登录/注册/策略生成/历史/知识库）
  - ✅ **里程碑 3 Agent 最小闭环**：`core/llm.py`（DeepSeek 封装）+ `core/prompt.py`（v3.1 强约束 JSON 提示词）+ `core/tools.py`（5 个工具注册表）+ `core/memory.py`（Redis 长期偏好，故障降级内存）+ `core/agent.py`（Planning → Tool Use Loop → Memory → 结构化输出 → Guardrails，非占位实现）
  - ✅ **里程碑 4 结构化输出攻坚**：`core/guardrails.py` 已实现 markdown 清洗 / JSON 提取 / `repair_strategy` 字段修复 / `sanity_check` 数值合理性校验 / 错误回灌重试（最多 3 次）/ `build_fallback` 规则降级；100 条回放失败率 **0.00%**（目标 <1%）；幻觉用例集 `tests/fixtures/hallucination_test_cases.yaml`（9 个用例）
  - ✅ **里程碑 5 RAG 知识库**：`rag/ingest.py`（robots.txt 检查 + 抓取 + 清洗 + 切片）、`rag/embedder.py`（BGE-small-zh）、`rag/store.py`（Chroma）、`rag/retriever.py`（BM25+向量混合检索 + platform 过滤 + Redis 上下文缓存 1h）、`rag/evaluator.py`；`/knowledge/ingest` 与 `/knowledge/search` 接口；检索上下文已注入 Agent Finalize 提示词；Recall@5 **100%**（12 条标注查询，目标 ≥70%）
  - ✅ **里程碑 6 执行 + 部署（代码完成）**：Mock 广告平台执行（`mock_ad_platform/api.py`）；`backend/Dockerfile`（多阶段 + uv + 非 root）、`frontend/Dockerfile`（node 构建 + nginx 反代 `/api`）、`docker-compose.prod.yml`（5 服务 + chroma/模型缓存卷）、`.github/workflows/ci.yml`（backend-core / backend-rag / frontend / docker-build 四个 job）
  - 🟡 **里程碑 6 收尾验收（未完成）**：本机 `docker build` / `docker compose -f docker-compose.prod.yml up -d --build` 运行验证、push 到 main 触发 CI 全绿尚未执行；真实 DeepSeek 全链路冒烟（服务未启动）待做

---

## 2. 环境与依赖清单

### 2.1 Docker 容器依赖（`docker-compose.yml`，均运行中）

| 服务     | 版本       | 端口映射      | 主要作用                      | 数据持久化位置                    |
|:------ |:-------- |:--------- |:------------------------- |:-------------------------- |
| MySQL  | 8.0      | 3306:3306 | 核心业务数据（用户/策略/任务/投放结果/知识库） | docker volume `mysql_data` |
| Redis  | 7-alpine | 6379:6379 | 用户长期偏好、RAG 检索上下文缓存（TTL 1h） | 开发 compose 无卷；生产 compose 同样无卷（经验证为可接受降级） |
| Chroma | latest   | 8001:8000 | 向量存储（RAG 知识库 `ad_policies` 集合） | 开发 compose 无卷；生产 compose 挂载 `chroma_data` |

> 生产编排 `docker-compose.prod.yml` 额外为 Chroma 挂载 `chroma_data`、为后端挂载 `model_cache:/data/hf`（BGE 模型缓存，首次启动自动下载）。

### 2.2 后端核心依赖（`backend/pyproject.toml`，uv.lock 锁定）

| 依赖包                                     | 版本                 | 作用说明                               |
|:--------------------------------------- |:------------------ |:---------------------------------- |
| fastapi                                 | ≥0.148             | Web 框架（SSE StreamingResponse）      |
| uvicorn                                 | ≥0.54              | ASGI 服务器                           |
| sqlalchemy                              | ≥2.1.5             | ORM（`Mapped[...]` 声明式风格）           |
| alembic                                 | ≥1.20              | 数据库迁移（autogenerate）                |
| pydantic / pydantic-settings            | ≥2.14 / ≥2.16      | DTO 与环境变量配置                        |
| pymysql + cryptography                  | ≥1.2.3 / ≥50       | MySQL 驱动（caching_sha2_password 认证） |
| redis                                   | ≥8.1               | Redis 客户端（长期偏好 + RAG 缓存）           |
| openai                                  | ≥3.35              | DeepSeek SDK 兼容入口（已接线）             |
| chromadb                                | ≥1.5.9             | 向量库客户端（已接线）                        |
| sentence-transformers                   | ≥6.2               | BGE-small-zh-v1.5 嵌入（torch 走 CPU 源） |
| rank-bm25                               | ≥0.2.2             | BM25 关键词检索                        |
| beautifulsoup4 / pyyaml                 | ≥4.15 / ≥6.0       | HTML 正文提取 / 幻觉用例 YAML 读取          |
| pyjwt + bcrypt                          | ≥2.15 / ≥5.0       | JWT 签发与密码哈希                        |
| httpx                                   | ≥0.28              | 异步 HTTP（测试/抓取用）                    |
| pytest / pytest-asyncio / asgi-lifespan / ruff | ≥9.1 / ≥1.4 / ≥2.1 / ≥0.17 | 测试与 lint（dev 组）            |

### 2.3 前端核心依赖（`frontend/package.json`）

| 依赖包                      | 版本              | 作用说明                                |
|:------------------------ |:--------------- |:----------------------------------- |
| react / react-dom        | ^19.3.1         | UI 框架                               |
| antd + @ant-design/icons | ^6.6.6 / ^6.3.4 | 组件库（Form/Table/Drawer/Descriptions） |
| react-router-dom         | ^7.18.4         | 路由（含 RequireAuth 守卫）                |
| axios                    | ^1.20.0         | HTTP 客户端（统一 `{code,data,msg}` 解包）   |
| zustand                  | ^5.0.15         | 状态管理（策略/认证两个 store）                 |
| vite                     | ^8.3.4          | 构建与 dev server（5173，代理 `/api`→8000） |
| typescript               | ~7.0.2          | 严格模式，无 any                          |
| oxlint                   | ^1.88.0         | lint（CI 第 11 章接入 ruff/eslint）       |
| vitest / jsdom / @vitest/coverage-v8 | ^5.0.5 / ^30.1.3 / ^5.0.5 | 前端单元测试（sse/format/store 共 14 例） |

---

## 3. 关键操作指令

### 3.1 基础设施启动 (Docker)

```bash
# 项目根目录执行；启动 MySQL/Redis/Chroma（后台）
docker compose up -d

# 查看容器状态 / 日志
docker compose ps
docker logs -f ai-ad-strategy-agent-mysql-1

# 停止
docker compose down
```

### 3.2 后端应用启动

```bash
cd backend

# 安装/同步依赖（uv 自动按 .python-version 使用 Python 3.12）
uv sync

# 开发模式启动（热更新）
uv run uvicorn app.main:app --reload --port 8000

# 数据库迁移（第 4 章流程）
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "说明"

# 测试（需先 docker compose up -d）
# 注意：在无法访问 HuggingFace 的环境，需加 HF_HUB_OFFLINE=1，否则加载本地缓存的 BGE 模型会卡住
HF_HUB_OFFLINE=1 uv run pytest                      # 全量 72 例
HF_HUB_OFFLINE=1 uv run pytest -m "not rag" -q      # 非 RAG 57 例
HF_HUB_OFFLINE=1 uv run pytest -m rag -q            # RAG 15 例（会重建 Chroma 测试集合）

# lint
uv run ruff check .
```

### 3.3 前端应用启动

```bash
cd frontend
pnpm install
pnpm dev        # http://localhost:5173
pnpm build      # tsc -b && vite build
pnpm lint       # oxlint
pnpm test       # vitest run（14 例）
```

### 3.4 生产编排与 CI

```bash
# 生产 Compose（frontend/backend/mysql/redis/chroma 五服务，读取根目录 .env）
docker compose -f docker-compose.prod.yml up -d --build

# 单元测试与验收摘要（最近一次实测 2026-12-14）
# 后端：72 passed（非 RAG 57 + RAG 15），需 HF_HUB_OFFLINE=1
# 前端：14 passed，oxlint 0 errors，build 成功
```

---

## 4. 当前服务运行状态与接口清单

### 4.1 服务状态总览

- [x] Docker 容器：MySQL 8（3306）、Redis 7（6379）、Chroma（8001→容器 8000）均运行中
- [ ] 后端服务（8000）：**本次核对时未启动**，按需执行 `uv run uvicorn app.main:app --reload --port 8000`
- [ ] 前端服务（5173）：**本次核对时未启动**，按需执行 `pnpm dev`
- [x] 测试验证：后端 72 例全过（`HF_HUB_OFFLINE=1`）；前端 14 例全过 + lint + build 通过

### 4.2 已有接口状态 (API Status)

统一响应 `{code, data, msg}`；认证方式 `Authorization: Bearer <JWT>`。

| 接口路径                              | 请求方法 | 功能描述            | 状态             | 备注                                        |
|:--------------------------------- |:---- |:--------------- |:-------------- |:----------------------------------------- |
| `/api/v1/auth/register`           | POST | 注册（返回 JWT）      | ✅ 可用           | 用户名冲突 409                                 |
| `/api/v1/auth/login`              | POST | 登录              | ✅ 可用           | 错误密码 401                                  |
| `/api/v1/strategies/generate`     | POST | SSE 流式生成策略      | ✅ 可用           | `event: log/task/result/error`；真实 Agent 主循环（DeepSeek + RAG 注入） |
| `/api/v1/strategies/{id}/execute` | POST | 模拟投放执行          | ✅ 可用           | 重复执行 400                                  |
| `/api/v1/strategies`              | GET  | 历史列表（page/size） | ✅ 可用           | 暂无 total，前端临时分页                           |
| `/api/v1/strategies/{id}`         | GET  | 详情（任务链+结果）      | ✅ 可用           | selectinload 防 N+1                        |
| `/api/v1/knowledge/ingest`        | POST | 抓取文档入库（需 JWT）    | ✅ 可用           | robots.txt 检查；切片+BGE+Chroma+MySQL；入库后刷新检索器 |
| `/api/v1/knowledge/search`        | GET  | 知识库混合检索（需 JWT）   | ✅ 可用           | query: q, top_k(1-20), platform             |
| `/health`                         | GET  | 健康检查            | ✅ 可用           | 里程碑 1 验收项                                 |

### 4.3 数据表（迁移 `5902692f7ad1` → `ba0ee43f7ca9`）

`users` / `strategies`（status 枚举 draft→confirmed→executed/failed）/ `tasks`（Agent 步骤日志，含 `prompt_tokens` / `completion_tokens`）/ `execution_results`（一对一）/ `documents` / `chunks`（embedding_id 指向 Chroma）

---

## 5. 后续开发注意事项

### 5.1 重点关注 / 易变文件清单

- **后端**：
  - `.env`（根目录）：本地开发用 `localhost`；`.env.example` 保留 docker 服务名（容器/生产用），切换部署方式时必改；`DEEPSEEK_MAX_TOKENS` / `DEEPSEEK_PLANNING_MODEL` 已新增
  - `app/config.py`：pydantic-settings 统一读环境变量，新增配置只加这里
  - `app/core/agent.py`：**已是真实实现**（DeepSeek + 5 工具 + Memory + Guardrails；SSE 事件协议不变）；改逻辑前先看 `docs/02-architecture/agent-design.md`
  - `app/core/guardrails.py`：四级防线（清洗 → 修复 → 重试 → 降级）+ `sanity_check`；调整校验阈值会影响失败率报告，需同步重跑 `tests/test_guardrails.py` 与 `test_hallucination.py`
  - `app/rag/`：`ingest.py` / `embedder.py`（BGE 模型惰性单例）/ `retriever.py`（混合检索 + Redis 缓存；入库后 `invalidate_retriever()`）/ `store.py` / `evaluator.py`
  - `alembic.ini`：**必须保持纯 ASCII**（中文 Windows 下 configparser 按 GBK 读会崩）
  - `app/models/` + `alembic/versions/`：表结构变更必须走迁移，禁止手改库
- **前端**：
  - `src/api/types.ts`：前后端契约单一来源，后端 DTO 变动必须同步
  - `src/utils/sse.ts`：SSE 解析（EventSource 无法带 JWT，必须用 fetch+ReadableStream）
  - `vite.config.ts`：`/api` 代理指向 8000
- **数据库**：迁移脚本即契约，`uv run alembic upgrade head` 是唯一建表入口
- **部署**：`backend/Dockerfile`、`frontend/Dockerfile`、`frontend/nginx.conf`、`docker-compose.prod.yml`、`.github/workflows/ci.yml`

### 5.2 隐含规范与开发约定（开发指南未提及但需遵守）

1. **JSON 中 Decimal 是字符串**：budget/cost 等字段前后端都以字符串传输，前端用 `utils/format.ts` 的 `formatMoney` 处理
2. **antd v6 消息提示**：统一 `App.useApp()` 取 `message`（静态方法无主题上下文），入口在 `main.tsx` 的 `<AntdApp>`
3. **Windows 终端验证纪律**： PowerShell 会把 stderr 彩色提示渲染成"报错红字"，以 `exitCode` 与关键字（`✓ built`）判断成败；`Invoke-WebRequest` 必须加 `-UseBasicParsing`
4. **uv 用法**：`uv` 独立版在 `~\.local\bin`，新开终端才能直接用 `uv` 命令
5. **幂等语义**：execute 不可重复执行（400）；SSE 失败策略标记 failed 并推 `error` 事件
6. **测试隔离**：`tests/conftest.py` 每个用例前后清库（FK 子表先删）；LLM 一律用 FakeLLM mock（零 Token 消耗、确定性）
7. **无外网环境测试**：`sentence-transformers` 加载本地 BGE 缓存时仍会尝试访问 HuggingFace，必须加 `HF_HUB_OFFLINE=1` 否则 pytest 会卡住
8. **RAG 测试标记**：RAG 用例统一 `pytestmark = pytest.mark.rag`，CI 拆独立 job（需要 Chroma + BGE 模型）

### 5.3 待办事项 (TODO) / 已知问题

- [ ] **里程碑 6 收尾验收**：本机 `docker build` 与 `docker compose -f docker-compose.prod.yml up -d --build` 运行验证；push 到 main 触发 GitHub Actions 全绿（见 `docs/07-retrospective/technical-review.md` 第 4 节）
- [ ] **真实 DeepSeek 冒烟**：`.env` 已配置真实 API Key，但所有测试均走 FakeLLM；需启动前后端后实际跑一次「表单 → SSE → 策略 → 执行」验证（当前 8000/5173 未运行）
- [ ] **RAG 真实语料**：评估与测试语料为 `backend/tests/fixtures/policy_docs/` 下 12 篇自建政策摘要样例，尚未通过 `/knowledge/ingest` 入库真实公开政策页
- [x] **文档补全**：原 6 篇 0 字节文档已补全 —— `docs/03-api/ad-platform-api.md`、`docs/04-prompts/agent-prompts.md`、`docs/05-testing/model-evaluation.md`、`docs/05-testing/test-cases.md`、`docs/07-retrospective/blog-outline.md`、`docs/07-retrospective/business-impact.md`
- [ ] `GET /strategies` 增加 total 返回（当前前端分页为临时方案）
- [ ] 上线前 `.env` 的 `JWT_SECRET` 换 ≥32 字节随机值（当前 `change-me` 仅 9 字节，测试输出 PyJWT 告警）
- [ ] 上线前 HTTPS 终止（域名+证书）与 Prometheus/Grafana 监控（见 `docs/06-deployment/monitoring.md`，当前仅基础日志）
- [ ] 模型延迟与 Token 成本对比（deepseek-chat vs deepseek-reasoner，回填 `docs/05-testing/model-evaluation.md`）
- [ ] 前端构建存在 chunk 超过 500kB 的提示（可后续做路由级代码分割）

---

## 6. 补充说明

- **目录速览**：`frontend/`（Vite SPA）/ `backend/app/`（api 路由、core Agent 与安全、rag 知识库检索、models 模型、schemas DTO、mock_ad_platform 模拟平台）/ `backend/alembic/`（2 个迁移）/ `backend/tests/`（5 个测试文件共 72 例 + fixtures 政策语料/标注集/幻觉用例）/ `docs/`（17 篇项目文档均已填充）/ `docs/07-retrospective/technical-review.md`（踩坑记录与 AI 协作采纳率，已更新至里程碑 6）；`model-evaluation.md` 中 deepseek-chat vs deepseek-reasoner 对比数据仍待真实环境实测回填
- **验收数据速查**：
  - 结构化输出：100 条回放首轮失败 5 例 → 重试救回 5 例 → 最终失败率 **0.00%**（`docs/05-testing/failure-rate-report.md`）
  - RAG 检索：12 条查询 Recall@5 **100%**、MRR **1.000**（`docs/05-testing/rag-evaluation-report.md`）
  - 测试：后端 72 passed（agent 11 / api 16 / guardrails 21 / hallucination 9 / rag 15），前端 14 passed（store 4 / sse 4 / format 6）
- **踩坑速查**：共记录 20+ 条，详见技术复盘文档第 2 节（alembic.ini 编码、Decimal JSON 字符串、uv PATH、Docker 守护进程等待、PowerShell stderr 误判、BGE 离线加载等）
- **接口文档**：本地 Swagger `http://localhost:8000/docs`；OpenAPI JSON `/openapi.json`
- **Git 状态**：工作区干净，最新提交 `8399047`（2026-12-14）
