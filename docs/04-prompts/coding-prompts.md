# 智能广告投放策略生成与执行 Agent — AI 编程提示词归档

> 本文档是《AI Coding 开发指南》的配套产物，存放喂给 CodeBuddy / Cursor / Copilot / Claude Code 的**可复用指令模板**。
> 每次开新对话或新模块时，先粘贴「第 0 章 全局上下文」建立约束，再从对应章节取指令片段发给模型。
> 所有 `{占位符}` 需替换成当前任务的具体值；方括号 `[可选]` 表示可按需取舍。

---

## 目录

- [第 0 章 全局上下文（每次必贴）](#第-0-章-全局上下文每次必贴)
- [第 1 章 项目初始化与环境](#第-1-章-项目初始化与环境)
- [第 2 章 数据模型与数据库](#第-2-章-数据模型与数据库)
- [第 3 章 API 接口与契约](#第-3-章-api-接口与契约)
- [第 4 章 前端页面与交互](#第-4-章-前端页面与交互)
- [第 5 章 AI Agent 核心（手写循环）](#第-5-章-ai-agent-核心手写循环)
- [第 6 章 RAG 知识库](#第-6-章-rag-知识库)
- [第 7 章 结构化输出稳定性攻坚](#第-7-章-结构化输出稳定性攻坚)
- [第 8 章 模拟广告平台与执行链路](#第-8-章-模拟广告平台与执行链路)
- [第 9 章 测试与质量保障](#第-9-章-测试与质量保障)
- [第 10 章 部署与 CI/CD](#第-10-章-部署与-cicd)
- [附录 A 跨模块修改时的追问模板](#附录-a-跨模块修改时的追问模板)
- [附录 B 模型容易犯的错（负面约束速查）](#附录-b-模型容易犯的错负面约束速查)

---

## 第 0 章 全局上下文（每次必贴）

### 0.1 固定开场白（System Prompt 级，放在每次对话最前面）

```
你正在协助开发项目「智能广告投放策略生成与执行 Agent」，技术栈为 React 18 + TypeScript（前端）与 Python 3.12 + FastAPI（后端），AI 模型为 DeepSeek，Agent 为手写循环（不依赖 LangChain）。

请严格遵守：
1. 只生成与当前任务相关的文件，不改动其他文件；
2. 所有外部依赖先写进 pyproject.toml / package.json，不要硬编码路径或版本；
3. 所有配置通过环境变量读取（backend/app/config.py，pydantic-settings），绝不硬编码密钥或数据库地址；
4. 生成的代码必须带类型注解（Python）或类型定义（TS 严格模式，禁止 any），关键函数带 docstring；
5. 每次生成后自检：是否处理了异常？是否有输入校验？是否写了对应测试？
6. 若需求有歧义，先提出 2-3 个选项让我确认，不要自行假设。

项目目录结构（必须遵守，新增文件按此层级归类）：

ad-agent/
├── README.md
├── docker-compose.yml
├── .github/workflows/ci.yml
├── .env.example
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   └── src/
│       ├── main.tsx / App.tsx
│       ├── api/            # client.ts / strategy.ts / types.ts
│       ├── pages/          # StrategyGenerate / History / Knowledge
│       ├── components/     # ConfigForm / StreamLog / StrategyResult
│       ├── store/          # useStrategyStore.ts (Zustand)
│       └── utils/sse.ts
├── backend/
│   ├── pyproject.toml / alembic.ini
│   ├── app/
│   │   ├── main.py / config.py / deps.py
│   │   ├── api/            # strategy.py / knowledge.py
│   │   ├── core/           # agent / llm / prompt / schemas / tools / memory / guardrails
│   │   ├── rag/            # ingest / embedder / retriever / evaluator
│   │   ├── models/         # user / strategy / task / document
│   │   ├── schemas/        # Pydantic DTO
│   │   ├── services/
│   │   └── mock_ad_platform/api.py
│   └── tests/              # conftest / test_agent / test_guardrails / test_api
└── docs/prompts/

当前任务：{在此填写具体任务}
```

### 0.2 角色与决策基线（用于强调"为什么这么定"）

```
本项目是为字节《AI 全栈》与腾讯相关岗位准备的深度作品集项目。关键决策已锁定，不要重新论证：
- 后端 Python 3.12 + FastAPI（岗位要求服务端为 Golang/Python/Java 之一，Python 是 AI 生态一等公民）；
- Agent 必须手写循环，不用 LangChain / AutoGen / CrewAI，以便面试能讲清 Planning / Tool Use / Memory 底层逻辑；
- 广告执行完全模拟（自建 Mock 平台 API），不接真实渠道；
- 项目深度为标准版：含 RAG 知识库 + 结构化输出稳定性攻坚（目标解析失败率 <1%）。
```

---

## 第 1 章 项目初始化与环境

### 1.1 前端脚手架初始化

```
基于目录结构（1.4 节）初始化前端项目，要求：React 18 + TS + Vite + Ant Design 5，
已配好 axios 与 zustand。写出 frontend/src/main.tsx 与 App.tsx，包含三个路由页面
（StrategyGenerate / History / Knowledge）的占位组件。生成 frontend/package.json 与
vite.config.ts，端口设为 5173 并配置代理 /api 转发到 http://localhost:8000。
```

### 1.2 后端依赖初始化（uv）

```
用 uv 初始化后端：cd backend && uv init，然后 uv add 以下依赖并写入 pyproject.toml：
fastapi uvicorn sqlalchemy alembic pydantic pydantic-settings redis httpx openai chromadb。
注意：不添加 langchain、langgraph、crewai 等任何 Agent 框架依赖。
```

### 1.3 docker-compose（MySQL + Redis + Chroma）

```
在仓库根目录生成 docker-compose.yml，定义三个服务：mysql:8.0（root 密码 rootpass，
库名 ad_agent，端口 3306，卷 mysql_data）、redis:7-alpine（端口 6379）、
chromadb/chroma:latest（容器内 8000 映射到宿主机 8001）。
```

### 1.4 .env.example 与 config.py

```
生成 .env.example，包含以下变量（留空值，注释说明用途）：
DEEPSEEK_API_KEY、DEEPSEEK_BASE_URL、DEEPSEEK_MODEL、DEEPSEEK_REASONER_MODEL、
DATABASE_URL、REDIS_URL、CHROMA_HOST、CHROMA_PORT、JWT_SECRET、JWT_EXPIRE_MINUTES、
CORS_ORIGINS。
然后生成 backend/app/config.py，用 pydantic-settings 的 BaseSettings 读取这些变量，
设置 env_file = ".env"，字段类型全部注解，密钥字段不打印到日志。
```

---

## 第 2 章 数据模型与数据库

### 2.1 生成全部 SQLAlchemy 2 模型

```
根据 ER 关系生成 backend/app/models/ 下全部 SQLAlchemy 2 模型（用 Mapped[...] / mapped_column 风格）：
- user.py：id, username(unique), hashed_password, created_at
- strategy.py：id, user_id(FK), goal_text, platform, budget, audience, raw_json(JSON), status(枚举), created_at
- task.py：id, strategy_id(FK), step_name, tool_name, input_json(JSON), output_json(JSON), latency_ms, status, created_at
- document.py：id, title, source_url(unique), content, ingested_at
并在 models/__init__.py 导出全部模型并定义 Base = DeclarativeBase。

要求：所有模型带 created_at 默认 datetime.utcnow；strategies.status 用 Python enum
（枚举值：pending/running/succeeded/failed/executed）；全部加类型注解与 docstring；
ForeignKey 配 cascade "all, delete-orphan"。
```

### 2.2 生成 Pydantic v2 DTO

```
在 backend/app/schemas/ 下生成与模型对应的 Pydantic v2 DTO，严格区分创建/读取：
- UserCreate / UserLogin / TokenResponse
- StrategyCreate(=GenerateRequest) / StrategyRead / StrategyDetail（含 tasks[] 与 execution_result）
- TaskRead
- DocumentRead / ChunkRead（含 score、source_url、platform 标签）
- ExecutionResultRead
所有 DTO 继承 BaseModel 且 model_config = ConfigDict(from_attributes=True)。
```

### 2.3 Alembic 迁移初始化

```
在 backend/ 初始化 Alembic：alembic init alembic，修改 alembic.ini 的 sqlalchemy.url 为
从 app.config.get_settings().DATABASE_URL 读取（不要硬编码），修改 alembic/env.py 引入
models.Base.metadata 以支持 --autogenerate。然后给出 init / upgrade head 命令序列。
```

---

## 第 3 章 API 接口与契约

> 接口清单与 JSON Schema 契约见 `openapi.yaml`（同目录产物）。所有提示词须要求模型"对照 openapi.yaml 实现"。

### 3.1 统一响应封装与异常处理

```
实现 backend/app/api/__init__.py 中的统一响应模型：所有非 SSE 接口返回
{ "code": 0, "data": <T>, "msg": "ok" }。写一个 response_model 装饰器或依赖项统一包装，
并定义异常处理器：参数错误→400、未认证→401、校验失败→422、限流→429、服务异常→500，
错误体结构为 { "code": <对应错误码>, "data": null, "msg": "<错误描述>" }。
```

### 3.2 认证接口

```
实现 POST /api/v1/auth/register 与 POST /api/v1/auth/login，请求体
{ username, password }，返回 { token }（JWT，HS256，过期时间从配置读）。
密码用 passlib[bcrypt] 哈希，用户名 3-32 位字母数字，密码 ≥ 8 位。
生成后必须写 tests/test_auth.py 覆盖注册重复用户、错误密码、字段过短。
```

### 3.3 策略生成接口（SSE 流式）

```
实现 POST /api/v1/strategies/generate，使用 FastAPI 的 StreamingResponse 返回 SSE
事件流（media_type="text/event-stream"）。事件格式严格为：

  event: log
  data: {"step": "plan", "message": "...", "ts": "..."}

  event: result
  data: <符合 StrategySchema 的完整 JSON 字符串>

  event: error
  data: {"message": "..."}

要求：调用 app.core.agent.run() 异步生成，每产生一条日志就 yield 一行 SSE；鉴权通过依赖注入
获取当前用户；用 asyncio.Queue 桥接 agent 的回调与流式响应；接口签名与请求体对照 openapi.yaml。
```

### 3.4 策略执行与历史接口

```
实现以下接口，全部对照 openapi.yaml 的请求/响应契约：
- POST /api/v1/strategies/{id}/execute：调用 mock_ad_platform 执行投放，返回 ExecutionResult
- GET  /api/v1/strategies：分页列表，支持 page/size 查询参数
- GET  /api/v1/strategies/{id}：详情，含 tasks 任务链与 execution_result，404 处理
写 tests/test_api.py 覆盖上述接口的鉴权拦截、参数校验、正常链路。
```

---

## 第 4 章 前端页面与交互

### 4.1 策略生成页（核心页）

```
实现 frontend/src/pages/StrategyGenerate.tsx：左栏 Ant Design Form（字段见 openapi.yaml 的
GenerateRequest：platform 用 Select 枚举、budget 数字输入最小值 100、duration_days 1-90、
audience 文本框、goal 枚举、constraints 可选文本框），提交后调用 api/strategy.ts 的
generateStrategy（使用 SSE，见 utils/sse.ts），右侧 StreamLog 组件实时追加日志，
最终 StrategyResult 组件渲染 JSON。要求：提交中禁用按钮、错误弹窗、useStrategyStore 管理状态、
TS 严格模式无 any。
```

### 4.2 SSE 工具函数

```
实现 frontend/src/utils/sse.ts：封装 fetch + ReadableStream 读取 text/event-stream，
解析 event: 与 data: 行，导出 parseSSE(stream) 异步生成器与 connectSSE(url, body, onEvent)。
不使用 EventSource（因为它只支持 GET 与无自定义 header，无法带 JWT）。
```

### 4.3 axios 客户端与类型

```
实现 frontend/src/api/client.ts：axios 实例 baseURL="/api/v1"，请求拦截器注入
Authorization: Bearer <token>（token 从 Zustand store 读），响应拦截器统一解包
{ code, data, msg }，code !== 0 时 reject 并触发全局错误提示。
实现 api/strategy.ts 与 api/types.ts，types.ts 中的类型必须与 openapi.yaml 的 schema 对齐。
```

### 4.4 历史与知识库页

```
实现 History.tsx：策略列表 Table（分页）、平台/状态筛选、点击行打开详情 Drawer（展示
预算分配表、创意文案、出价建议、任务链时间线、执行结果指标）。
实现 Knowledge.tsx：输入 URL 表单调用 POST /knowledge/ingest，展示返回的 chunks_count；
检索测试区输入 query 调用 GET /knowledge/search，展示带 score 与来源 URL 的切片列表。
```

---

## 第 5 章 AI Agent 核心（手写循环）

### 5.1 DeepSeek 封装

```
实现 backend/app/core/llm.py：封装 OpenAI SDK 兼容客户端（base_url 与 api_key 从 config 读），
暴露三个方法：
- chat(messages, tools=None, json_mode=False) -> str
- reasoner_chat(messages) -> str   # 走 deepseek-reasoner 做复杂规划
- embed(texts) -> list[list[float]]（用于 RAG，注意这不是模型嵌入，仅作占位/转 chromadb）
所有方法带超时、重试（指数退避，最多 3 次）、限流等待与异常分类。
```

### 5.2 工具定义与注册表

```
实现 backend/app/core/tools.py，定义以下 5 个工具与注册表 TOOL_REGISTRY：
- query_platform_policy(platform) -> str
- calculate_budget_split(budget, duration_days, goal) -> dict
- generate_ad_copy(product, audience, platform) -> list[dict]
- estimate_performance(budget, audience, platform) -> dict
- save_to_memory(preference) -> str
每个工具函数签名明确、带 docstring 与类型；同时导出 get_tool_schema(name) 返回给 LLM 的
OpenAI tools 格式描述；工具执行记录 input/output/latency_ms 以便落库 task 表。
```

### 5.3 提示词模板

```
实现 backend/app/core/prompt.py，保留版本迭代注释：
- SYSTEM_PROMPT_V1：无 RAG，纯角色设定
- SYSTEM_PROMPT_V2：注入 {rag_context} 与引用标记要求
- SYSTEM_PROMPT_V3：强约束 JSON 输出（"你必须只输出合法 JSON，不要包含 markdown 代码块标记"）
- build_user_prompt(platform, budget, duration_days, audience, goal, constraints, rag_context)
  用 f-string 或 Template 安全拼接，不要手写字符串格式化
```

### 5.4 Agent 主循环（核心）

```
实现 backend/app/core/agent.py 的 Agent 主循环，流程如下：

  用户请求 → [1] Planning（生成执行计划 steps）
           → [2] Tool Use Loop（对每步：决策用哪个工具 → 调工具 → 拿结果）
           → [3] Memory（短期：本会话历史；长期：Redis 存用户偏好）
           → [4] 结构化输出（生成符合 StrategySchema 的 JSON）
           → [5] Guardrails（校验失败则重试/降级）

要求：
- 实现 run(user_input, history, user_id, on_log) 异步生成器，on_log(step, message) 用于推送 SSE
- Planning 阶段用 reasoner 模型，产出 steps[]（每步含 tool_name + args）
- Tool Loop 从 TOOL_REGISTRY 取工具执行，异常时 on_log 记录但不中断
- Memory：短期存最近 N 轮 history；长期通过 Redis（key=user:{id}:prefs）读写偏好
- 结构化输出：finalize 要求 JSON，交给 guardrails 校验
- 失败重试上限 MAX_RETRIES=2，超限走 fallback 模板
```

### 5.5 Memory 模块

```
实现 backend/app/core/memory.py：
- ShortTermMemory：基于 list 的滑动窗口，最多保留 N 轮，序列化/反序列化 history
- LongTermMemory：基于 Redis，提供 save_preference(user_id, key, value)、
  get_preferences(user_id)、inject_to_prompt(user_id) -> str（拼成"用户偏好"段落）
```

---

## 第 6 章 RAG 知识库

### 6.1 文档抓取与切片

```
实现 backend/app/rag/ingest.py：给定 URL 抓取页面（尊重 robots.txt，用 urllib.robotparser），
清洗 HTML 提取正文（trafilatura 或 readability），按 500 字、100 字重叠切片，
过滤 < 50 字的碎片。入库 documents 与 chunks 表，返回 chunks_count。
注意：只抓公开政策页，抓取前打印来源 URL 与 robots 判定结果。
```

### 6.2 嵌入与向量库

```
实现 backend/app/rag/embedder.py：封装 BGE-small-zh 嵌入（用 sentence-transformers，本地加载），
导出 embed(texts) -> list[list[float]]。
实现 ChromaDB 客户端封装（backend/app/rag/store.py）：连接配置化的 Chroma（HTTP 或 PersistentClient），
按 collection_name="platform_policies" 管理，写入时把 chunk.id 作为 chroma 的 id 以便关联回 chunks 表。
```

### 6.3 混合检索与评估

```
实现 backend/app/rag/retriever.py：混合检索（BM25 + 向量）RRF 融合，
导出 hybrid_search(query, platform=None, top_k=5) -> list[ChunkWithScore]。
BM25 用 rank_bm25；向量召回用 embedder + Chroma；RRF 常数 k=60。
实现 backend/app/rag/evaluator.py：离线评估指标 recall@k、MRR、命中率，
提供 evaluate(dataset: list[{query, gold_chunk_ids}]) 方法并打印报告。
```

### 6.4 知识库 API

```
实现 backend/app/api/knowledge.py：
- POST /api/v1/knowledge/ingest，请求体 { url }，返回 { chunks_count }
- GET  /api/v1/knowledge/search，query 参数 q / top_k / platform，返回 Chunk[]
  调用 retriever.hybrid_search，带鉴权依赖与异常兜底（检索失败时返回空列表而非 500）。
```

---

## 第 7 章 结构化输出稳定性攻坚

### 7.1 Guardrails 校验器

```
实现 backend/app/core/guardrails.py：
- validate(raw: str, schema) -> tuple[dict|None, bool, str]：容忍并剥离 ```json 代码块、
  首尾多余文本、BOM；用 jsonschema 校验 StrategySchema
- finalize_with_feedback(history, context, error_msg)：把校验错误反馈给 LLM 要求修正
- fallback(raw: str) -> dict：降级模板，从 raw 中正则抽取能识别的字段，缺字段填默认值，
  并标记 validated=false，前端据此提示"策略未完全通过校验"
目标：端到端解析失败率 <1%（用 tests/test_guardrails.py 统计，覆盖 100+ 条脏样本）。
```

### 7.2 脏样本与对抗测试

```
生成 backend/tests/fixtures/dirty_outputs.txt，包含 100+ 条 LLM 常见异常输出：
含 markdown 代码块、前后多余自然语言、截断 JSON、多余逗号、单引号、嵌套转义、全角标点、
中英文混排、超大数值、字段缺失、枚举越界。写 tests/test_guardrails.py 逐条跑 validate，
断言解析成功率 ≥ 99%，fallback 对无法修复的脏数据至少能产出合法降级 JSON。
```

---

## 第 8 章 模拟广告平台与执行链路

### 8.1 Mock 广告平台

```
实现 backend/app/mock_ad_platform/api.py：用 FastAPI APIRouter 模拟广告平台，
提供 POST /mock/campaigns 创建投放计划，返回 mock_campaign_id；提供 GET 查询投放结果。
执行逻辑为纯随机/确定性模拟：impressions ~ budget*CTR 量级、clicks 按 CTR 抽样、cost ≤ budget，
ctr / cpc 按平台与营销目标做差异化系数，种子用 strategy.id 保证可复现。
```

### 8.2 执行服务

```
实现 backend/app/services/execution.py：execute_strategy(strategy_id) 调用 mock_ad_platform，
把返回的 impressions/clicks/cost/ctr 写入 execution_results 表，更新 strategies.status=executed。
带事务：mock 调用失败则 status=failed 并保留错误原因，不污染其他记录。
```

---

## 第 9 章 测试与质量保障

### 9.1 测试脚手架

```
实现 backend/tests/conftest.py：提供 test client（httpx.AsyncClient + asgi_transport）、
SQLite 内存库或测试 MySQL 的 fixture、Redis 测试实例 fixture、mock DeepSeek 响应 fixture、
mock_chroma fixture。所有测试异步（pytest-asyncio，mode=auto），fixture 作用域按需设。
```

### 9.2 Agent / API / Guardrails 测试

```
按以下要求补齐测试：
- tests/test_agent.py：mock LLM 返回，验证 planning→tool loop→finalize 链路、重试逻辑、
  SSE 事件顺序（log* → result 或 error）
- tests/test_api.py：鉴权拦截、参数校验、策略生成到执行的全链路
- tests/test_guardrails.py：100+ 脏样本成功率统计、Schema 合法性断言
目标：核心模块行覆盖率 ≥ 80%。
```

### 9.3 代码质量工具配置

```
生成 pyproject.toml 的 [tool.ruff] 与 [tool.mypy] 段（ruff 规则：E/F/W/I/UP/B/SIM，
line-length=100；mypy strict_optional=true、ignore_missing_imports=false）；
生成 frontend/.eslintrc.cjs、frontend/tsconfig.json 的 strict:true 与 noUncheckedIndexedAccess:true；
生成根目录 pytest.ini 与 .pre-commit-config.yaml（ruff + black + mypy + eslint + tsc）。
```

---

## 第 10 章 部署与 CI/CD

### 10.1 Dockerfile

```
生成两个 Dockerfile：backend/Dockerfile（python:3.12-slim，uv 安装依赖，uvicorn 启动，
非 root 用户运行）与 frontend/Dockerfile（node:20-alpine 构建，nginx:alpine 托管静态产物，
内含 nginx.conf 把 /api 反代到后端、SSE 长连接不缓冲）。
```

### 10.2 根 docker-compose（含应用服务）

```
扩展根目录 docker-compose.yml，新增 backend 与 frontend 服务（build context 指向各自目录，
depends_on mysql/redis/chroma，读 .env），以及 nginx 反向代理服务统一暴露 80 端口。
```

### 10.3 GitHub Actions CI

```
生成 .github/workflows/ci.yml：lint（ruff + eslint + tsc）、test（pytest，启动 mysql/redis
service container）、build（前后端分别 docker build）、push（仅 main 分支推送到 GHCR）。
密钥通过 secrets 注入，缓存 pip/uv/pnpm。
```

---

## 附录 A 跨模块修改时的追问模板

当模型提议修改多个文件或引入新依赖时，先用这段追问锁定范围：

```
在动手前先回答：
1. 这次改动会新增/修改哪些文件，各自职责是什么？
2. 是否需要新增依赖？若需要，列出包名、用途、是否会增加冷启动/镜像体积显著负担。
3. 是否破坏现有 openapi.yaml 契约或已有数据库迁移？若是，给出迁移脚本与向后兼容方案。
4. 是否引入了对 DeepSeek / 数据库 / Redis / Chroma 的新依赖路径？若是，如何 mock 以便单测。
5. 给出最小可验证步骤（命令序列），让我能在本地 3 步内跑通。
```

## 附录 B 模型容易犯的错（负面约束速查）

```
- 禁止：引入 LangChain / LangGraph / CrewAI / AutoGen 等 Agent 框架。本项目 Agent 必须手写。
- 禁止：把 DEEPSEEK_API_KEY / 数据库密码 / JWT_SECRET 硬编码进代码或示例配置（必须读环境变量）。
- 禁止：用 EventSource 调带 JWT 的 SSE 接口（EventSource 不支持自定义 header，用 fetch + ReadableStream）。
- 禁止：TS 里写 any / as any 绕过类型检查（用 unknown + 类型守卫，或补缺失的类型定义）。
- 禁止：LLM 输出直接 json.loads（必须经 guardrails 清洗，容忍 ```json 代码块与脏输出）。
- 禁止：同步阻塞调用（httpx 用 async、数据库用 asyncpg/aiomysql 或 async_session）。
- 禁止：SSE 流在异常时静默中断（必须 yield 一个 event: error 再关闭流）。
- 禁止：生成 UUID/时间戳时用本地时间而无时区（统一 UTC，存库前转 datetime）。
- 禁止：Mock 投放结果用纯随机无种子（必须可复现，种子 = strategy.id）。
- 禁止：RAG 抓取忽略 robots.txt 或爬取非公开/版权受限内容。
```
