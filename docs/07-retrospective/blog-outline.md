# 技术博客大纲（系列文章规划）

> 对应《AI Coding 开发指南》12.5 节「写系列技术博客」。定位：面向 1–3 年经验的 AI 应用/后端开发者，
> 用本项目真实代码、真实踩坑与量化数据讲清「LLM 应用落地」的工程问题，而不是框架 API 教程。
> 以下大纲中的数字与文件引用均可在仓库中核对；标注「待补」的为需要真实环境实测后才能写的内容。

## 系列总览

| # | 标题（暂定） | 核心问题 | 主要素材 | 状态 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 不依赖 LangChain，手写一个能上线的广告策略 Agent | Agent 的 Planning / Tool Use / Memory / Guardrails 底层怎么落地 | `core/agent.py`、`core/llm.py`、`core/tools.py`、`core/memory.py`、`core/prompt.py` | 可成稿 |
| 2 | 把大模型 JSON 解析失败率压到 <1%：四级防线实战 | 结构化输出不稳定的真实排查与修复 | `core/guardrails.py`、`prompt.py` v3.1、`failure-rate-report.md`、踩坑 #18/#21 | 可成稿 |
| 3 | 零框架 RAG：BM25 + BGE + Chroma 混合检索与离线评估 | 小语料政策库如何做到可追溯、可量化 | `rag/*.py`、`rag-evaluation-report.md`、踩坑 #22/#23/#24 | 可成稿 |
| 4 | SSE 流式 Agent 的前后端联调踩坑 | EventSource 带不了 JWT、跨块解析、代理缓冲 | `frontend/src/utils/sse.ts`、`StreamLog.tsx`、`nginx.conf`、`core/sse.py` | 可成稿 |
| 5 | 从零到 CI/CD：FastAPI + React 项目的容器化与流水线 | 多阶段构建、torch 镜像瘦身取舍、4 job CI | `Dockerfile`×2、`docker-compose.prod.yml`、`ci.yml`、踩坑 #25 | 待补真实验证结果 |
| 6 | 真实模型效果复盘：deepseek-chat vs deepseek-reasoner | 成本、延迟、稳定性的实测对比 | `tasks` 表采集数据、`model-evaluation.md` | 待实测数据 |

---

## 第 1 篇：不依赖 LangChain，手写一个能上线的广告策略 Agent

- **目标读者**：想理解 Agent 底层机制、而非只会调框架的开发者。
- **要回答的问题**：
  1. 为什么不用 LangChain？（面试易讲清 Planning/Tool Use/Memory；避免过度封装）
  2. 一次生成请求从表单到策略 JSON 经历了什么？
  3. 工具调用失败了怎么办？LLM 编造工具名怎么办？
- **文章结构**：
  1. 项目要解决的问题与完整链路图（表单 → RAG 预检索 → Planning → Tool Use → Memory → Finalize → Guardrails → SSE → 模拟执行）。
  2. 手写循环的 6 个关键设计：
     - `run()` 是异步生成器，按 `(event_type, payload)` 产出 SSE 事件；
     - PlanSchema 约束计划结构，工具注册表白名单 + 异常降级为 `{"error": ...}` 不中断循环；
     - 5 个工具中 4 个是确定性纯函数（预算拆分、效果预估等），从源头减少幻觉；
     - 短期记忆 = 请求生命周期内的 `history`，长期记忆 = Redis 偏好列表（失败降级内存字典）；
     - LLM 调用指数退避重试 + `response_format=json_object` + `max_tokens` 上限；
     - token 用量与每步耗时通过 `task` 事件落库 `tasks` 表。
  3. 代码走读：`core/agent.py` 主循环逐段解释。
  4. 测试策略：FakeLLM 让主循环测试零网络、零 Token、确定性。
- **可配图**：Agent 主循环时序图；一次真实运行的任务链（`llm_plan` → 工具步骤 → `llm_finalize`）。
- **写作提醒**：不要只贴代码，重点讲「为什么这样设计」以及每个降级点。

## 第 2 篇：把大模型 JSON 解析失败率压到 <1%：四级防线实战

- **目标读者**：做过 LLM 应用、被 JSON 解析折磨过的工程师。
- **开头钩子（真实故事）**：开启 `response_format=json_object` 后，模型首轮仍缺少 `bid_suggestion.mode/suggested_bid`、`constraints` 类型错误，错误回灌重试 3 次全败，最后靠规则模板降级兜住（踩坑 #18）。
- **文章结构**：
  1. 先把失败分类：markdown 包裹、前后多余解释、字段缺失、类型错误（数字变字符串）、截断、数值幻觉。
  2. 四级 + 两道补强防线：
     - ① Prompt 强约束 + v3.1 JSON 骨架 few-shot；
     - ② 代码清洗 `strip_markdown` / `extract_json_object`；
     - ②.5 字段修复 `repair_strategy`（只补缺不覆盖已有值）；
     - ③ Pydantic 校验 + 错误回灌重试（最多 3 次）；
     - ③.5 合理性校验 `sanity_check`（预算/周期一致、阶段天数与预算求和、隐含 CPM 20–200、CTR 0.1%–10%）；
     - ④ 规则模板降级 `build_fallback`，保证前端永远有可用结果。
  3. 量化验收怎么做：100 条回放语料覆盖各失败形态 → 首轮失败 5 例、重试救回 5 例、最终失败率 **0.00%**；对比第 7 章优化前后同一真实请求的表现。
  4. 可迁移的经验：可救的输出优先修而不是重试；数值 hallucination 要用事实约束校验；降级不是失败而是 SLA 的一部分。
- **可配图**：四级防线流程图；失败形态分布表（clean 62 / missing_field 12 / markdown 8 / numeric_string 6 / prose 6 / truncated 3 / hallucination 2 / type_error 1）。

## 第 3 篇：零框架 RAG：BM25 + BGE + Chroma 混合检索与离线评估

- **目标读者**：需要给垂直领域 LLM 应用补领域知识的开发者。
- **文章结构**：
  1. 业务需求：广告平台政策合规，生成策略必须「有据可依、引用可追溯」。
  2. 数据流：抓取（robots.txt 检查）→ HTML 提纯 → 清洗 → 句子边界切片（512 字符 / 50 重叠）→ BGE-small-zh-v1.5 → Chroma（cosine）→ 混合检索。
  3. 混合检索细节：中文 BM25 按字/词一元化切分（未引 jieba 的取舍）；两路分数 min-max 归一化后 0.5/0.5 加权；`platform` metadata 精确过滤；Redis 缓存 `(platform, audience, goal)` 上下文 1 小时。
  4. 与 Agent 集成：Agent 启动时预检索并注入 Finalize 提示词，`query_platform_policy` 工具复用同一上下文，Finalize 在 `policy_references` 标注来源。
  5. 评估：12 条标注查询 → Recall@5 **100%**、MRR **1.000**（诚实说明：语料为自建原创摘要样例，真实公开政策页需通过 `/knowledge/ingest` 入库后重评）。
  6. 踩坑：`sentence-transformers` 6.x API 更名 `get_embedding_dimension`；torch CPU 源 `explicit=true` 的多索引冲突；无外网环境需 `HF_HUB_OFFLINE=1`（踩坑 #22/#23/#24）。
- **可配图**：RAG 架构图；混合检索打分示意；评估报告表格。

## 第 4 篇：SSE 流式 Agent 的前后端联调踩坑

- **目标读者**：做流式 AI 前端 + FastAPI 后端的全栈开发者。
- **核心坑点**：
  - `EventSource` 无法携带 `Authorization` 头 → 改用 `fetch` + `ReadableStream` 手写 SSE 解析；
  - 一个事件被 TCP 拆成多块到达 → 跨块缓冲拼接、多行 `data:` 合并（有 Vitest 用例保障）；
  - FastAPI `StreamingResponse` 需要 `Cache-Control: no-cache` / `X-Accel-Buffering: no`，nginx 反代需 `proxy_buffering off` + 300s 读超时；
  - 流内异常必须转为 `event: error` 并把策略标记 `failed`；
  - antd v6 静态 `message` 无主题上下文 → `App.useApp()`（踩坑 #16）。
- **文章结构**：协议设计（`log` / `task` / `result` / `error` 事件类型与载荷）→ 前端解析器实现 → 服务端生成器实现 → 反代配置 → E2E 验收演示（浏览器流式日志 + 策略渲染）。

## 第 5 篇：从零到 CI/CD：FastAPI + React 项目的容器化与流水线

- **目标读者**：需要把个人项目做成可部署形态的开发者。
- **文章结构**：
  1. 环境分层：本地开发（宿主机热更新 + docker compose 中间件）vs 生产 compose（5 服务全容器）。
  2. 后端镜像：`python:3.12-slim` 多阶段、`uv sync --frozen --no-dev`、非 root 用户、启动自动 `alembic upgrade head`、`/health` 探活；诚实地讲 torch + sentence-transformers 导致镜像约 2.5GB 的取舍与后续瘦身方向（分离嵌入服务 / 按需下载模型）。
  3. 前端镜像：node 构建 + nginx 托管，`/api` 反代与 SSE 关闭缓冲。
  4. 配置管理：`.env` + `.env.example` 的宿主机/容器地址差异通过 compose `environment` 覆盖。
  5. CI 四 job：backend-core（ruff + 非 RAG 测试）、backend-rag（Chroma 服务 + BGE 模型）、frontend（oxlint + vitest + build）、docker-build（仅 main 推送 GHCR）。
  6. 踩坑：国内访问 Docker Hub 超时（镜像源只用于本地验证，不写死进 Dockerfile）；PowerShell stderr 误判；`.dockerignore` 细节。
- **待补**：本机/CI 完整构建耗时、镜像体积实测、CI 全绿截图与流水线日志。

## 第 6 篇：真实模型效果复盘：deepseek-chat vs deepseek-reasoner

- **目标读者**：关心 LLM 应用成本与选型的工程师。
- **文章结构**：
  1. 双模型设计：`DEEPSEEK_PLANNING_MODEL` 可独立切换规划模型。
  2. 评估维度：首轮通过率、端到端耗时、`llm_plan`/`llm_finalize` 耗时、prompt/completion tokens、降级率、生成质量（计划是否合理、文案可用性、引用是否准确）。
  3. 采集方法：`tasks` 表 SQL 聚合（见 `model-evaluation.md` 第 3.3 节）。
  4. 真实对比结果与单次生成成本估算。
  5. 结论：什么场景值得用 reasoner、什么场景 chat 足够、缓存与温度策略如何配合。
- **待补**：真实多组采样数据（当前 `docs/05-testing/model-evaluation.md` 第 5 节留空待回填）。

---

## 写作素材索引

| 素材 | 位置 |
| :--- | :--- |
| 26 条踩坑与修正记录（编号可引用） | `docs/07-retrospective/technical-review.md` 第 2 节 |
| AI 协作采纳率统计 | `docs/07-retrospective/technical-review.md` 第 3 节 |
| 100 条回放失败率报告 | `docs/05-testing/failure-rate-report.md` |
| RAG 检索评估报告 | `docs/05-testing/rag-evaluation-report.md` |
| 业务价值测算（含假设说明） | `docs/07-retrospective/business-impact.md` |
| 架构与设计细节 | `docs/02-architecture/`（system-architecture / agent-design / rag-knowledge-base / database-schema） |

## 发布前检查清单

- [ ] 每个量化结论都能在仓库内找到对应文件/命令复现；
- [ ] 明确区分「已实测」与「估算/待测」（尤其是成本与业务收益）；
- [ ] 代码片段与当前实现一致，标注文件路径与函数名；
- [ ] 不暴露 `.env` 中的密钥、本地用户名/绝对路径；
- [ ] RAG 语料为自建摘要，不宣称是平台官方原文。
