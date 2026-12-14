# 部署指南

> 对应《AI Coding 开发指南》第 11 章。本文档记录本项目真实的部署链路与验证状态。

## 1. 环境分层

| 环境 | 启动方式 | 中间件 | 应用进程 |
| :--- | :--- | :--- | :--- |
| 本地开发 | `docker compose up -d` + 宿主机 `uv run uvicorn` / `pnpm dev` | docker-compose.yml（MySQL/Redis/Chroma） | 宿主机直接运行（热更新） |
| 生产/容器 | `docker compose -f docker-compose.prod.yml up -d --build` | 同一 compose 编排（含数据卷） | backend/frontend 容器 |

## 2. 本地开发启动（已验收）

```bash
# 1. 中间件
docker compose up -d

# 2. 后端（8000）
cd backend && uv run uvicorn app.main:app --reload --port 8000

# 3. 前端（5173，/api 代理到 8000）
cd frontend && pnpm dev
```

验收标准：`curl localhost:8000/health` 返回 `{"status":"ok"}`；浏览器访问 `http://localhost:5173`。

## 3. 生产 Compose（docker-compose.prod.yml）

五个服务：`frontend`（nginx:80，对外端口由 `.env` 的 `FRONTEND_PORT` 控制）、`backend`（uvicorn:8000，入口自动执行 `alembic upgrade head`）、`mysql`、`redis`、`chroma`。

```bash
# 构建并启动（需根目录 .env 配置 DEEPSEEK_API_KEY 等）
docker compose -f docker-compose.prod.yml up -d --build

# 查看状态 / 日志
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f backend

# 停止
docker compose -f docker-compose.prod.yml down
```

关键设计：
- **配置全部走 `.env`**（env_file）；容器内互通用服务名（`mysql`/`redis`/`chroma`）覆盖 `.env` 中的宿主机地址；
- **数据卷**：`mysql_data`（业务数据）、`chroma_data`（向量数据）、`model_cache`（BGE 模型缓存，首次启动自动下载）；
- **后端非 root 运行**（uid 10001），健康检查探活 `/health`；
- **nginx SSE 配置**：`/api` 反代关闭缓冲（`proxy_buffering off`）+ 300s 读超时，保证策略生成流式输出实时到达；
- **迁移入口**：`docker-entrypoint.sh` 启动前自动 `alembic upgrade head`。

## 4. 镜像说明

| 镜像 | 基础 | 构建方式 | 备注 |
| :--- | :--- | :--- | :--- |
| backend | `python:3.12-slim` 多阶段 | `uv sync --frozen --no-dev`，仅拷贝 `.venv` 到运行阶段 | 含 torch/sentence-transformers，约 2.5GB（RAG 嵌入模型成本） |
| frontend | `node:20-alpine` 构建 + `nginx:alpine` 托管 | `pnpm install --frozen-lockfile` + `pnpm build` | 产物为静态文件，nginx 反代 `/api` |

## 5. 已知待办

- [ ] 本机执行 `docker build -t ad-agent-backend:test ./backend` 完整验证（Docker Hub 直连超时，需配置镜像源或科学网络；CI 中 GitHub Runner 可直接拉取）
- [ ] 如需国内网络拉取 `python:3.12-slim` 等基础镜像：Docker Desktop → Settings → Docker Engine 增加 `registry-mirrors`（如 `https://docker.m.daocloud.io`）
- [ ] HTTPS 终止（生产域名 + 证书）未配置，当前为 HTTP
