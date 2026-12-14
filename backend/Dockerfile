# 后端多阶段构建（开发指南 11.1 / 11.4：uv 管理依赖、非 root 用户）
# 注意：RAG 依赖（torch/sentence-transformers）使镜像较大（约 2.5GB），
# 属于嵌入模型的必要成本；如需瘦身可在后续迭代拆分 RAG 为独立服务。

# ---------- 阶段 1：依赖构建 ----------
FROM python:3.12-slim AS builder

ENV UV_SYSTEM_PYTHON=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev --no-install-project

# ---------- 阶段 2：运行时 ----------
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH \
    HF_HOME=/data/hf

WORKDIR /app

# 非 root 用户运行（11.4）
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data/hf \
    && chown -R appuser:appuser /data /app

COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser alembic.ini ./
COPY --chown=appuser:appuser docker-entrypoint.sh ./
COPY --chown=appuser:appuser app ./app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)" || exit 1

# 用 sh 显式执行，避免 COPY 丢失可执行位
ENTRYPOINT ["sh", "docker-entrypoint.sh"]
