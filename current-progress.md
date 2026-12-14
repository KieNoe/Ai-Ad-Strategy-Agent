# 项目阶段总结报告

> 智能广告投放策略生成与执行 Agent · 最后更新：2026-10-22

## 1. 项目概述

- **当前阶段**：里程碑 2「数据 + 接口」已完成并通过验收（开发指南第 3-6 章全部落地），准备进入里程碑 3「Agent 最小闭环」（第 7 章）
- **技术栈概览**：
  - 前端：React 19 + TypeScript 7 + Vite 8 + Ant Design 6 + Zustand 5 + React Router 7 + axios
  - 后端：Python 3.12（uv 管理）+ FastAPI + Pydantic v2 + SQLAlchemy 2 + Uvicorn + PyMySQL
  - 数据库：MySQL 8（业务）+ Redis 7（缓存/队列）+ ChromaDB（向量，RAG 待建）
  - AI：DeepSeek API（OpenAI 兼容 SDK，已装依赖未接线）；Agent 为手写循环（不依赖 LangChain）
- **阶段目标达成情况**：
  - ✅ 环境搭建与一键启动（docker compose 起 MySQL/Redis/Chroma）
  - ✅ 6 张业务表 + Alembic 迁移（`5902692f7ad1`）
  - ✅ 认证（JWT）+ 策略 CRUD + SSE 流式生成 + 模拟执行共 6 个接口，13 个集成测试全过
  - ✅ 前端全部页面（登录/注册/策略生成/历史/知识库），playwright 真实浏览器 E2E 全流程通过
  - ⏳ Agent 主循环当前为**规则模板占位实现**（`app/core/agent.py`），第 7 章替换为 DeepSeek 实现

---

## 2. 环境与依赖清单

### 2.1 Docker 容器依赖（`docker-compose.yml`，均运行中）

| 服务     | 版本       | 端口映射      | 主要作用                      | 数据持久化位置                    |
|:------ |:-------- |:--------- |:------------------------- |:-------------------------- |
| MySQL  | 8.0      | 3306:3306 | 核心业务数据（用户/策略/任务/投放结果/知识库） | docker volume `mysql_data` |
| Redis  | 7-alpine | 6379:6379 | 缓存、流式任务状态、简易队列（第 7 章启用）   | 无（纯内存，后续按需加卷）              |
| Chroma | latest   | 8001:8000 | 向量存储（RAG，第 9 章启用）         | 无（后续补卷，见待办）                |

### 2.2 后端核心依赖（`backend/pyproject.toml`，uv.lock 锁定）

| 依赖包                                     | 版本                 | 作用说明                               |
|:--------------------------------------- |:------------------ |:---------------------------------- |
| fastapi                                 | ≥0.148             | Web 框架（SSE StreamingResponse）      |
| uvicorn                                 | ≥0.54              | ASGI 服务器                           |
| sqlalchemy                              | ≥2.1.5             | ORM（`Mapped[...]` 声明式风格）           |
| alembic                                 | ≥1.20              | 数据库迁移（autogenerate）                |
| pydantic / pydantic-settings            | ≥2.14 / ≥2.16      | DTO 与环境变量配置                        |
| pymysql + cryptography                  | ≥1.2.3 / ≥50       | MySQL 驱动（caching_sha2_password 认证） |
| redis                                   | ≥8.1               | Redis 客户端（第 7 章接入）                 |
| openai                                  | ≥3.35              | DeepSeek SDK 兼容入口（第 7 章接线）         |
| chromadb                                | ≥1.5.9             | 向量库客户端（第 9 章接线）                    |
| pyjwt + bcrypt                          | ≥2.15 / ≥5.0       | JWT 签发与密码哈希                        |
| httpx                                   | ≥0.28              | 异步 HTTP（测试/抓取用）                    |
| pytest / pytest-asyncio / asgi-lifespan | ≥9.1 / ≥1.4 / ≥2.1 | 集成测试（dev 组）                        |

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

# 集成测试（需先 docker compose up -d）
uv run pytest
```

### 3.3 前端应用启动

```bash
cd frontend
pnpm install
pnpm dev        # http://localhost:5173
pnpm build      # tsc -b && vite build
pnpm lint       # oxlint
```

### 3.4 测试与验收

```bash
# 后端：13 个集成测试（httpx ASGI + 真实 MySQL）
cd backend && uv run pytest

# 全链路冒烟（PowerShell）
curl http://localhost:8000/health        # {"status":"ok"}
# 浏览器 E2E（playwright-cli，已全局安装）
playwright-cli open http://localhost:5173
```

---

## 4. 当前服务运行状态与接口清单

### 4.1 服务状态总览

- [x] MySQL 8：运行中（3306，6 张表 + alembic_version 已建）
- [x] Redis 7：运行中（6379，探活 PONG）
- [x] Chroma：运行中（8001→容器 8000，heartbeat 正常）
- [x] 后端服务：运行中（8000，`/docs` 可访问）
- [x] 前端服务：运行中（5173，`/api` 代理到 8000 已验证）

### 4.2 已有接口状态 (API Status)

统一响应 `{code, data, msg}`；认证方式 `Authorization: Bearer <JWT>`。

| 接口路径                              | 请求方法 | 功能描述            | 状态             | 备注                                        |
|:--------------------------------- |:---- |:--------------- |:-------------- |:----------------------------------------- |
| `/api/v1/auth/register`           | POST | 注册（返回 JWT）      | ✅ 可用           | 用户名冲突 409                                 |
| `/api/v1/auth/login`              | POST | 登录              | ✅ 可用           | 错误密码 401                                  |
| `/api/v1/strategies/generate`     | POST | SSE 流式生成策略      | ✅ 可用（占位 Agent） | `event: log/task/result/error`；第 7 章换 LLM |
| `/api/v1/strategies/{id}/execute` | POST | 模拟投放执行          | ✅ 可用           | 重复执行 400                                  |
| `/api/v1/strategies`              | GET  | 历史列表（page/size） | ✅ 可用           | 暂无 total，前端临时分页                           |
| `/api/v1/strategies/{id}`         | GET  | 详情（任务链+结果）      | ✅ 可用           | selectinload 防 N+1                        |
| `/api/v1/knowledge/ingest`        | POST | 抓取文档入库          | ⏳ 第 9 章        | 前端页面已就绪，404 友好降级                          |
| `/api/v1/knowledge/search`        | GET  | 知识库检索           | ⏳ 第 9 章        | 同上                                        |
| `/health`                         | GET  | 健康检查            | ✅ 可用           | 里程碑 1 验收项                                 |

### 4.3 数据表（迁移 `5902692f7ad1`）

`users` / `strategies`（status 枚举 draft→confirmed→executed/failed）/ `tasks`（Agent 步骤日志）/ `execution_results`（一对一）/ `documents` / `chunks`（embedding_id 指向 Chroma）

---

## 5. 后续开发注意事项

### 5.1 重点关注 / 易变文件清单

- **后端**：
  - `.env`（根目录）：本地开发用 `localhost`；`.env.example` 保留 docker 服务名（容器/生产用），切换部署方式时必改
  - `app/config.py`：pydantic-settings 统一读环境变量，新增配置只加这里
  - `app/core/agent.py`：**占位实现**，第 7 章整体替换（`run()` 签名与 SSE 事件协议不变）
  - `alembic.ini`：**必须保持纯 ASCII**（中文 Windows 下 configparser 按 GBK 读会崩）
  - `app/models/` + `alembic/versions/`：表结构变更必须走迁移，禁止手改库
- **前端**：
  - `src/api/types.ts`：前后端契约单一来源，后端 DTO 变动必须同步
  - `src/utils/sse.ts`：SSE 解析（EventSource 无法带 JWT，必须用 fetch+ReadableStream）
  - `vite.config.ts`：`/api` 代理指向 8000
- **数据库**：迁移脚本即契约，`uv run alembic upgrade head` 是唯一建表入口

### 5.2 隐含规范与开发约定（开发指南未提及但需遵守）

1. **JSON 中 Decimal 是字符串**：budget/cost 等字段前后端都以字符串传输，前端用 `utils/format.ts` 的 `formatMoney` 处理
2. **antd v6 消息提示**：统一 `App.useApp()` 取 `message`（静态方法无主题上下文），入口在 `main.tsx` 的 `<AntdApp>`
3. **Windows 终端验证纪律**： PowerShell 会把 stderr 彩色提示渲染成"报错红字"，以 `exitCode` 与关键字（`✓ built`）判断成败；`Invoke-WebRequest` 必须加 `-UseBasicParsing`
4. **uv 用法**：`uv` 独立版在 `~\.local\bin`，新开终端才能直接用 `uv` 命令
5. **幂等语义**：execute 不可重复执行（400）；SSE 失败策略标记 failed 并推 `error` 事件
6. **测试隔离**：`tests/conftest.py` 每个用例前后清库（FK 子表先删）

### 5.3 待办事项 (TODO) / 已知问题

- [ ] **第 7 章**：DeepSeek 封装 + 手写 Planning/Tool Use 循环 + Memory，替换 `agent.py` 占位实现
- [ ] **第 8 章**：Guardrails 四级方案（markdown 清洗→重试→降级），100 条回放失败率 <1%
- [ ] **第 9 章**：RAG 知识库（ingest/search 接口、BGE 嵌入、混合检索、召回@5 ≥70%）
- [ ] **第 10/11 章**：测试补全 + Dockerfile + docker-compose.prod + GitHub Actions CI
- [ ] `GET /strategies` 增加 total 返回（当前前端分页为临时方案）
- [ ] 上线前 `.env` 的 `JWT_SECRET` 换 ≥32 字节随机值（当前 `change-me` 仅 9 字节，PyJWT 告警）
- [ ] Chroma/Redis 数据卷与重启稳定性（第 9/11 章处理）
- [ ] `docs/` 下 8 个空占位文档（测试/部署/复盘等）随对应章节填充

---

## 6. 补充说明

- **目录速览**：`frontend/`（Vite SPA）/ `backend/app/`（api 路由、core 安全与 Agent、models 模型、schemas DTO、mock_ad_platform 模拟平台）/ `backend/alembic/`（迁移）/ `backend/tests/`（集成测试）/ `docs/`（17 篇项目文档）/ `docs/07-retrospective/technical-review.md`（**踩坑记录与 AI 协作采纳率，持续更新**）
- **踩坑速查**：共记录 17 条，高频问题——alembic.ini 编码、Decimal JSON 字符串、uv PATH、Docker 守护进程等待、PowerShell stderr 误判，详见技术复盘文档第 2 节
- **接口文档**：本地 Swagger `http://localhost:8000/docs`；OpenAPI JSON `/openapi.json`
