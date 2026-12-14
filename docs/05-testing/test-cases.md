# 测试用例与测试策略

> 对应《AI Coding 开发指南》第 10 章。记录当前仓库已落地的自动化测试清单、运行方式与验收对照。
> 最近一次实测：2026-12-14，后端 72 passed（非 RAG 57 + RAG 15），前端 14 passed，oxlint 0 errors，`pnpm build` 通过。

## 1. 测试分层与运行方式

| 层 | 工具 | 位置 | 数量 | 依赖 |
| :--- | :--- | :--- | :--- | :--- |
| 后端单元 / 集成 | pytest 9 + pytest-asyncio + httpx ASGITransport + asgi-lifespan | `backend/tests/` | 57（非 RAG） | MySQL（`clean_db` 清库）；LLM 使用 FakeLLM |
| 后端 RAG 集成 | pytest marker `rag` | `backend/tests/test_rag.py` | 15 | MySQL + Chroma + 本地 BGE-small-zh 模型 |
| 前端单元 | Vitest 5 + jsdom | `frontend/src/**/*.test.ts` | 14 | 无外部服务 |
| 前端静态检查 / 构建 | oxlint、tsc + vite | `frontend/` | — | — |
| 后端 Lint | ruff（E/F/I/W/UP，忽略 E501/UP046/UP047） | `backend/` | — | — |
| E2E | playwright-cli（里程碑 2 验收时人工执行，未固化为仓库脚本） | — | — | 运行中的前后端 + 中间件 |

### 1.1 运行命令

```bash
# 后端全量（无外网环境必须加 HF_HUB_OFFLINE=1，否则加载本地 BGE 缓存会卡住）
cd backend
HF_HUB_OFFLINE=1 uv run pytest          # 72 passed
HF_HUB_OFFLINE=1 uv run pytest -m "not rag" -q   # 57 passed
HF_HUB_OFFLINE=1 uv run pytest -m rag -q         # 15 passed（会重建 Chroma 测试集合）
uv run ruff check .

# 前端
cd frontend
pnpm test      # 14 passed
pnpm lint      # 0 warnings / 0 errors
pnpm build     # tsc -b && vite build
```

CI（`.github/workflows/ci.yml`）拆分为 4 个 job：`backend-core`（ruff + `pytest -m "not rag"`）、`backend-rag`（Chroma 服务 + `pytest -m rag`）、`frontend`（oxlint + vitest + build）、`docker-build`（仅 main 分支推送 GHCR）。

### 1.2 测试隔离与夹具

- `tests/conftest.py` 的 `clean_db` fixture 在每个用例前后按外键顺序清空 6 张业务表（`execution_results` → `tasks` → `chunks` → `strategies` → `documents` → `users`）。
- `client` fixture 使用 `LifespanManager(app)` + `AsyncClient(transport=ASGITransport(app=app))`，不发起真实端口网络。
- `FakeLLM` / `mock_llm` fixture 替换 `app.core.agent.DeepSeekLLM`，按脚本返回 `PlanSchema` 与 Finalize 文本，保证零 Token、确定性；默认计划包含 4 个确定性工具调用。
- RAG 模块级夹具 `seeded_retriever` 重置 `ad_policies` 集合并入库 `fixtures/policy_docs/*.md` 共 12 篇；空语料用例结束后会重新播种，避免污染后续评估。

## 2. 后端测试清单

### 2.1 Agent 主循环与工具（`tests/test_agent.py`，11 例）

| 用例 | 验证点 |
| :--- | :--- |
| `test_run_happy_path` | 计划 → 2 个工具调用 → 校验通过 → 产出 `result`；`daily_budget` 与阶段占比正确；工具结果进入 history |
| `test_run_retry_after_markdown_garbage` | 首轮输出被 markdown 包裹且缺失字段 → 触发 1 次重试后成功 |
| `test_run_fallback_after_max_retries` | 连续垃圾输出 → 重试耗尽 → 规则模板降级仍返回可用策略 |
| `test_run_unknown_tool_degrades` | 计划包含未知工具 → 返回 error 结果但不中断主循环 |
| `test_budget_split_math` | 预算拆分：日均、阶段天数之和 = 周期、预算之和 = 总预算、比例合理 |
| `test_budget_split_invalid_input` | 预算/周期非正数 → 返回 error |
| `test_estimate_performance_positive` | 预估曝光/CTR/CPC 为正且数值合理 |
| `test_query_platform_policy` | 平台政策查询可用（含静态知识降级路径） |
| `test_save_to_memory_with_fake_redis` | 长期偏好写入/读取真实走 `Memory`（使用假 Redis 客户端），保留最近 20 条 |
| `test_registry_exposes_five_tools` | 注册表暴露 5 个工具及其参数 Schema |
| `test_registry_tool_exception_degrades` | 工具执行抛异常 → 注册表捕获并返回 error，不中断 |

### 2.2 API 集成（`tests/test_api.py`，16 例）

| 用例 | 验证点 |
| :--- | :--- |
| `test_register_then_login` | 注册自动返回 JWT；登录成功 |
| `test_duplicate_register_conflict` | 重名注册 409 |
| `test_login_wrong_password_401` | 错误密码 401 |
| `test_missing_token_401` | 缺失 Token 401 |
| `test_invalid_token_401` | 非法 Token 401 |
| `test_generate_strategy_sse_flow` | SSE 全流程：`log*` → `task*` → `result`，策略与任务链落库 |
| `test_generate_budget_below_minimum_422` | 预算 <100 返回 422（统一错误包） |
| `test_generate_invalid_platform_422` | 平台枚举外返回 422 |
| `test_generate_unauthorized_401` | 未认证生成 401 |
| `test_generate_fallback_after_max_retries` | LLM 连续非法输出 → 降级策略仍成功推送 `result` 并落库 |
| `test_generate_retry_then_success` | 首次非法 → 重试成功；任务链含重试步骤 |
| `test_strategy_list_pagination` | 历史列表按 page/size 分页倒序 |
| `test_strategy_detail_not_found_404` | 不存在策略详情 404 |
| `test_strategy_isolated_between_users` | 用户只能看到/操作自己的策略 |
| `test_execute_strategy` | 模拟执行返回结果、落库、状态更新为 `executed` |
| `test_execute_twice_400` | 重复执行返回 400（幂等语义） |

### 2.3 Guardrails 与 100 条回放（`tests/test_guardrails.py`，21 例）

| 分组 | 用例 | 验证点 |
| :--- | :--- | :--- |
| 清洗提取 | `test_strip_markdown_fence`、`test_extract_json_with_prose`、`test_extract_json_no_braces` | 剥离 ```json 包裹；截取首个 `{` 到最后一个 `}`；无花括号原样返回 |
| 校验 | `test_validate_valid_json`、`test_validate_markdown_wrapped`、`test_validate_type_error_feedback`、`test_validate_truncated_json`、`test_validate_extra_text_prefix` | 合法 JSON 通过；markdown 包裹/前后解释文字可清洗通过；类型错误与截断返回可回灌的错误信息 |
| 字段修复 | `test_repair_fills_missing_bid_suggestion`、`test_repair_fills_missing_performance_estimate`、`test_repair_fills_missing_phases_and_copies`、`test_repair_coerces_numeric_strings`、`test_repair_fixes_constraints_type`、`test_repair_does_not_override_present_fields` | 缺失嵌套字段按顶层数据推导；数字字符串强转；`constraints` 纠正；已有字段不被覆盖 |
| 合理性校验 | `test_sanity_flags_budget_mismatch`、`test_sanity_flags_absurd_impressions`、`test_sanity_flags_absurd_ctr`、`test_sanity_flags_phase_days_mismatch`、`test_sanity_passes_valid_output` | 拦截预算不一致、隐含 CPM 超出 20–200、CTR 超出 0.1%–10%、阶段天数不符；合法输出无误报 |
| 降级 | `test_build_fallback_valid` | 规则模板可通过 Schema 与合理性校验 |
| 量化验收 | `test_replay_failure_rate_below_1_percent` | 100 条回放语料（覆盖 clean 62、markdown 8、missing_field 12、numeric_string 6、prose 6、truncated 3、type_error 1、hallucination 2）：首轮失败 5，重试救回 5，最终失败率 0.00% < 1%；同时重写 `docs/05-testing/failure-rate-report.md` |

### 2.4 幻觉与边界（`tests/test_hallucination.py`，9 例，参数化自 `fixtures/hallucination_test_cases.yaml`）

| 用例 | 期望 | 验证点 |
| :--- | :--- | :--- |
| 平台选不存在的渠道（tiktok） | 请求拒绝 | API 层 422 |
| 周期超过 90 天上限（120 天） | 请求拒绝 | API 层 422 |
| 预算低于 100 元下限（50 元） | 请求拒绝 | API 层 422 |
| 受众为空 | 请求拒绝 | API 层 422 |
| 预算 100 元却要覆盖全网 | 幻觉拦截 | `sanity_check` 命中 `CPM`、`CTR` 问题 |
| 受众为所有人且文案绝对化 | 合法进入 | 受众描述本身合法（文案合规由 RAG 政策覆盖） |
| LLM 篡改用户预算（10000→99999） | 幻觉拦截 | `sanity_check` 命中 `预算`、`日均预算` |
| 阶段天数与周期矛盾 | 幻觉拦截 | `sanity_check` 命中阶段天数问题 |
| 正常输出不应被拦截 | 通过 | 合法策略 `sanity_check` 无误报 |

### 2.5 RAG 知识库（`tests/test_rag.py`，15 例，`@pytest.mark.rag`）

| 分组 | 用例 | 验证点 |
| :--- | :--- | :--- |
| 清洗切片 | `test_clean_text_collapses_whitespace`、`test_extract_text_from_html`、`test_chunk_text_size_and_overlap`、`test_chunk_text_short_input_single_chunk`、`test_chunk_text_empty_input` | 去零宽/压缩空白；HTML 去 script/style/nav 提取标题正文；长度受控且相邻重叠；短文本单片；空输入空列表 |
| 入库检索 | `test_ingest_file_creates_documents`、`test_retrieve_relevant_chunk`、`test_retrieve_platform_filter`、`test_retrieve_empty_corpus`、`test_knowledge_search_api` | 文件入库生成 documents/chunks 并写入 Chroma；相关查询命中对应政策摘要；platform 精确过滤；空语料返回空；`/knowledge/search` 接口可用 |
| 评估与工具接入 | `test_evaluate_recall_at_5_above_target`、`test_query_platform_policy_uses_rag`、`test_query_platform_policy_rag_context_reuse`、`test_query_platform_policy_static_fallback`、`test_embedder_dim_and_similarity` | 12 条标注查询 Recall@5 ≥ 70%（实测 100%）；政策工具优先 RAG、复用预检索上下文、无检索时静态降级；BGE 向量维度与语义相似度正常 |

## 3. 前端测试清单（`pnpm test`，14 例）

| 文件 | 用例 | 验证点 |
| :--- | :--- | :--- |
| `src/utils/sse.test.ts`（4 例） | 逐块解析 event/data 并回调；跨块边界事件正确拼接；多行 data 合并为一条；无 body 响应抛错 | fetch+ReadableStream 的 SSE 解析器（EventSource 无法携带 JWT） |
| `src/utils/format.test.ts`（6 例） | 格式化 Decimal 字符串为人民币；兼容数字入参；非法值返回占位符；格式化 ISO 时间；非法时间原样返回；千分位整数 | 金额/时间/计数展示边界（含空串曾误返回 `¥0.00` 的回归用例） |
| `src/store/useStrategyStore.test.ts`（4 例） | 追加日志不清空旧日志；`clearLogs` 清空；设置当前策略与执行结果；`loading`/`executing` 状态切换 | Zustand 策略状态管理 |

## 4. 验收对照（PRD 4.1–4.3）

| 验收项 | 状态 | 证据 |
| :--- | :--- | :--- |
| 认证注册/登录/401 | ✅ | `test_api.py` 认证 5 例 |
| 表单校验（预算下限、周期上限、平台枚举） | ✅ | 422 用例 + 幻觉用例 1–4 |
| SSE 流式生成与结果落库 | ✅ | `test_generate_strategy_sse_flow` 等 5 例；里程碑 2 playwright E2E 通过 |
| 模拟执行闭环与不可重复执行 | ✅ | `test_execute_strategy`、`test_execute_twice_400` |
| 历史列表与用户隔离 | ✅ | 分页/详情/隔离 3 例 |
| JSON 解析失败率 < 1% | ✅ 0.00% | `test_replay_failure_rate_below_1_percent` + 失败率报告 |
| 连续 3 次非法 JSON 降级不白屏 | ✅ | Agent + API 两层降级用例 |
| 抗幻觉边界用例 | ✅ 9/9 | `test_hallucination.py` |
| RAG 召回率@5 ≥ 70% | ✅ 100% | `test_evaluate_recall_at_5_above_target` + 评估报告 |
| 知识库入库/检索/平台过滤 | ✅ | RAG 集成 5 例 |
| 前端单测 + lint + 构建 | ✅ | 14 passed、0 lint 错误、build 成功 |
| 部署与 CI | 🟡 待收尾 | Dockerfile/compose.prod/ci.yml 就绪；本机 `docker build`、prod compose 启动、push 后 CI 全绿未验证 |

## 5. 待补充的测试（TODO）

- [ ] 真实 DeepSeek 冒烟测试（当前所有自动化测试均 mock LLM；`.env` 已有 Key 但本次核对时服务未启动）；
- [ ] 将里程碑 2 的 playwright E2E 流程固化为仓库内可重复执行的脚本；
- [ ] 生产 compose 启动后的健康检查/接口冒烟脚本；
- [ ] `POST /api/v1/knowledge/ingest` 的接口级自动化测试（当前覆盖了入库函数与 search 接口，ingest 网络抓取依赖外网故未纳入自动化）；
- [ ] 并发/限流场景测试（多用户同时生成、LLM 超时与 429 退避路径）。
