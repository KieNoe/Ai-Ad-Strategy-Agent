# 技术复盘报告（持续更新）

> 对应《AI Coding 开发指南》第 12 章：AI 协作采纳率统计（12.3）与踩坑记录（12.4）。
> 每完成一个里程碑或遇到值得复盘的问题，在此持续追加。

---

## 1. 项目进度总览（截至 2026-10-22）

| #   | 里程碑        | 范围                                                                 | 状态    | 验收证据                                                                                                                                                                                                                                          |
| --- | ---------- | ------------------------------------------------------------------ | ----- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | 环境 + 骨架    | 指南第 3 章：uv + Python 3.12、pnpm + Vite 前端骨架、后端依赖、.env、docker-compose | ✅ 已完成 | `docker compose up -d` 一键启动 MySQL/Redis/Chroma 并探活（mysqladmin ping / redis-cli PONG / chroma heartbeat）；`curl localhost:8000/health` 返回 `{"status":"ok"}`；`/docs` 200；`localhost:5173/api/v1/health` 经前端代理返回 ok；`pnpm build` + `pnpm lint` 通过 |
| 2   | 数据 + 接口    | 指南第 4 章：Alembic 迁移 + 模型 + Pydantic DTO + 注册登录/策略 CRUD          | ✅ 已完成 | 第 4 章 6 表迁移 `5902692f7ad1`；第 5 章 6 接口 + 13 个集成测试全过；第 6 章前端全部页面完成，playwright E2E 通过：未登录跳转 /login → 注册自动登录 → 表单校验 → SSE 流式生成（日志+策略渲染）→ 确认执行（mock_15 曝光 100,000）→ 历史列表 → 详情抽屉（4 个任务链）；`pnpm build`/`pnpm lint` 通过 |
| 3   | Agent 最小闭环 | 指南第 5 章 API 契约、第 6 章前端页面、第 7 章 DeepSeek 封装 + 手写循环                  | ⬜ 未开始 | —                                                                                                                                                                                                                                             |
| 4   | 结构化输出攻坚    | 指南第 8 章：Guardrails 四级方案，100 条回放失败率 <1%                             | ⬜ 未开始 | —                                                                                                                                                                                                                                             |
| 5   | RAG 知识库    | 指南第 9 章：抓取/切片/混合检索/评估，召回@5 ≥ 70%                                   | ⬜ 未开始 | —                                                                                                                                                                                                                                             |
| 6   | 执行 + 部署    | 指南第 10/11 章：Mock 投放 + Dockerfile + CI/CD                           | ⬜ 未开始 | —                                                                                                                                                                                                                                             |

**当前环境事实（复现用）**：uv 独立版位于 `~\.local\bin`；Python 3.12.15 由 uv 托管（`backend/.python-version` 锁定）；中间件端口 MySQL 3306 / Redis 6379 / Chroma 8001→容器 8000（宿主机 8000 留给 FastAPI）；本地 `.env` 用宿主机地址（`localhost`），`.env.example` 保留 docker 服务名（供容器内/生产使用）。

---

## 2. 踩坑与修正记录（12.4）

| #   | 日期    | 模块  | 问题                                                        | 原因                               | 解决方案                                                                                                                         | 复盘角度                              |
| --- | ----- | --- | --------------------------------------------------------- | -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | --------------------------------- |
| 1   | 10-19 | 环境  | pip 安装的 `uv` 在终端无法直接调用                                    | uv 的 Scripts 目录不在 PATH           | 安装官方独立版 `irm https://astral.sh/uv/install.ps1 | iex`，落在 `~\.local\bin`            |
| 2   | 10-19 | 后端  | `uv init` 默认生成 `src/` 布局，与开发指南 1.4 约定的 `app/` 布局冲突        | uv 默认 src-layout                 | `mv src/backend app`，并在 `pyproject.toml` 配置 `[tool.uv.build-backend] module-name="app" module-root="."`，重新 `uv lock` 验证可编辑安装 | "开发指南即契约"——目录结构必须机器可校验地执行         |
| 3   | 10-19 | 后端  | 调整目录后需重新锁定                                                | `pyproject` 变更使 `uv.lock` 与安装态失效 | `uv lock` + `uv run` 全依赖导入冒烟（含 chromadb 等重依赖）                                                                                | 锁文件是环境可复现的底线                      |
| 4   | 10-19 | 前端  | `axios` response 拦截器解包后 TS 报 TS2345（返回值非 `AxiosResponse`） | 拦截器契约要求返回完整 response 对象          | 改为**门面封装**：内部拦截请求头，对外暴露 `get<T>/post<T>` 泛型方法，用 `unwrap<T>` 按 `{code,data,msg}` 统一格式解包并抛业务错误                                 | 体现 TS 严格模式下的类型设计，而不是 `as any` 糊过去 |
| 5   | 10-19 | 前端  | 删除 Vite 模板残留（`App.css`、`assets/`）避免死代码                    | 模板与本项目 UI 方案无关                   | 骨架按指南 1.4 重建                                                                                                                 | 空壳项目也要干净，lint 0 警告                |
| 6   | 10-19 | 部署  | Docker Compose v2 警告 `version` 字段已废弃                      | 指南 3.3 原文使用 `version: "3.9"`     | 保留指南原样（无害，仅警告）；第 11 章写 `docker-compose.prod.yml` 时移除                                                                         | 指南与工具链版本存在"合理偏离"时先记录、后统一          |
| 7   | 10-20 | 环境  | Docker Desktop 安装后终端仍提示 `docker` 无法识别                     | 安装程序写入的 PATH 对已启动的终端不生效          | 重启终端 / IDE 后恢复                                                                                                               | 面试可讲"环境问题先查 PATH，再查服务"            |
| 8   | 10-20 | 验证  | PowerShell 把 vite/pnpm 写到 stderr 的彩色提示渲染成"报错红字"           | PowerShell 对 stderr 流默认着色        | 以 `exitCode` 与输出关键字（如 `✓ built`）判断成败，不凭颜色                                                                                    | 自动化验证要解析结构化信号，不能靠肉眼               |
| 9   | 10-22 | 数据库 | `alembic revision --autogenerate` 报 `UnicodeDecodeError: 'gbk' codec can't decode byte 0xa1` | 中文 Windows 下 configparser 按 GBK 读取 alembic.ini，文件中文字节非法 | **alembic.ini 必须保持纯 ASCII**，中文说明放 env.py docstring（.py 默认 UTF-8） | 跨平台配置文件的编码陷阱；"先修编码、再查逻辑" |
| 10  | 10-22 | 环境  | Docker Desktop 关闭后 `docker compose ps` 报 `dockerDesktopLinuxEngine` 管道不存在 | 守护进程未运行 | 启动 Docker Desktop 并轮询 `docker info` 就绪后再操作；MySQL 重启后需等 `mysqladmin ping` 再跑迁移 | 迁移类操作要对"依赖服务就绪"做显式等待 |
| 11  | 10-22 | 数据库 | SQLAlchemy `Enum` 落库为枚举成员**名**（DRAFT）而非**值**（draft） | `sqlalchemy.Enum` 默认持久化 `.name`，可用 `values_callable` 改为 `.value` | 保留默认：ORM 读回仍是枚举对象，Pydantic 序列化按值输出 `draft`，前后端契约不受影响；仅裸 SQL 查询时需注意大小写 | 类型系统边界处的"默认行为"要验证而不是假设 |
| 12  | 10-22 | 后端  | 集成测试断言 `data["cost"] <= 10000` 报 `TypeError: '<=' not supported` | Pydantic v2 将 Decimal 序列化为 JSON 字符串（防精度丢失） | 测试与前端消费时统一 `float(...)` 转换；前后端契约中 Decimal 字段即字符串 | 金额跨 JSON 边界的表示要显式约定 |
| 13  | 10-22 | 环境  | PyJWT 警告 `InsecureKeyLengthWarning: HMAC key is 9 bytes` | `.env` 中 `JWT_SECRET=change-me` 仅 9 字节 | 开发环境可忽略；上线前必须换成 ≥32 字节随机值（已列入待办） | 安全默认值要在部署清单里显式检查 |
| 14  | 10-22 | 验证  | `Invoke-WebRequest` 报"非交互模式，朗读和提示功能不可用" | Windows PowerShell 5.1 默认走 IE 解析引擎 | 加 `-UseBasicParsing` 参数 | Windows 原生命令行工具的隐藏依赖，脚本要显式声明 |
| 15  | 10-22 | 前端  | playwright-cli 快照 YAML 中文显示为乱码 | 快照文件 UTF-8，PowerShell 按 GBK 读取显示 | 仅影响查看；验证以 DOM 结构、英文关键字（ref/button/cell）与接口数据为准 | 自动化验收要信结构化信号，不信终端渲染 |
| 16  | 10-22 | 前端  | antd v6 静态 `message` 脱离上下文无主题 | 静态方法不经过 App 容器 | `main.tsx` 用 `<AntdApp>` 包裹，页面统一 `App.useApp()` 取 message | 组件库版本升级后 API 惯例变化，按官方推荐写法接入 |
| 17  | 10-22 | 前端  | JSX 误输入独立 `>` 字符、漏 import `Space` | 手写大段 JSX 的常见失误 | `tsc -b` 构建即拦截，未流入运行期 | "构建通过"是最低门槛的自动化验收 |

---

## 3. AI 协作采纳率统计（12.3）

| 模块                             | AI 生成占比 | 人工修改点                   | 采纳率   | 典型修改原因       |
| ------------------------------ | ------- | ----------------------- | ----- | ------------ |
| 环境搭建命令（pnpm/uv/docker compose） | ~100%   | 无                       | ~100% | —            |
| 后端 pyproject / app 骨架          | ~95%    | `src/→app/` 目录修正、构建后端配置 | ~90%  | 与指南目录结构对齐    |
| 前端脚手架 + 路由/布局                  | ~95%    | 删除模板残留、路由占位文案           | ~95%  | 项目定制         |
| `api/client.ts` 拦截器            | 60%     | 重写为门面封装（见踩坑 #4）         | ~60%  | TS 类型安全      |
| 占位页面/组件/store/sse 工具           | ~100%   | 无                       | ~100% | 类型与文档字符串一次到位 |
| 数据模型（6 表 + DTO）               | ~95%    | ExecutionResult/Chunk 归类进 strategy.py/document.py（对齐指南 1.4 四文件） | ~95%  | 目录契约优先 |
| Alembic env.py 配置              | ~90%    | URL 注入改为 `settings.database_url`；ini 改 ASCII 注释 | ~90%  | 硬编码地址治理 + Windows 编码坑 |
| API 层（auth/strategy + 统一异常） | ~90% | execute 重复执行语义改为 400；异常处理器拆分三类 | ~90% | 幂等性与统一错误码设计 |
| Agent 占位实现 + Mock 平台 | ~95% | 占位逻辑标注"第 7 章替换"边界 | ~95% | 先契约后实现（12.1） |
| 集成测试（13 例） | ~90% | Decimal 字符串比较修正 | ~90% | JSON 边界类型处理 |
| 前端页面（生成/历史/知识库 + 登录注册） | ~90% | 历史页因后端无 total 改为前端分页；知识库页 404 友好降级 | ~90% | 契约边界处的体验兜底 |
| E2E 验收（playwright） | ~95% | 快照中文乱码仅显示层问题 | ~95% | 以 DOM/接口信号断言 |

> 统计口径：各里程碑期间的全部生成与修改；后续里程碑按同样口径追加。

---

## 4. 待回填的复盘素材

- [ ] 里程碑 3：第 7 章 Agent 主循环（DeepSeek 封装替换占位实现）+ 手写循环 + 工具注册
- [ ] 第 9 章：知识库 ingest/search 后端接口（前端页面已就绪等接口）
- [ ] 分页增强：`GET /strategies` 增加 total 返回（当前列表接口无总数，前端分页为临时方案）
- [ ] 上线前：`.env` 的 `JWT_SECRET` 换成 ≥32 字节随机值（见踩坑 #13）
- [ ] 里程碑 4：JSON 解析失败率攻坚数据（目标 <1%，附 `failure_rate_report.md`）
- [ ] 里程碑 4：幻觉测试集 `hallucination_test_cases.yaml` 与幻觉率
- [ ] 里程碑 5：RAG 召回率@5 / MRR 报告（目标召回@5 ≥ 70%）
- [ ] 里程碑 6：CI 绿灯记录、部署链路耗时
- [ ] 全程：Token 成本与延迟对比（deepseek-chat vs deepseek-reasoner）
