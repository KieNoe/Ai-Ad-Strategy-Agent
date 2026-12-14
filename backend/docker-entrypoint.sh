#!/bin/sh
# 容器入口：先执行数据库迁移，再启动服务（保证表结构最新）
set -e

echo "[entrypoint] Running database migrations..."
alembic upgrade head

echo "[entrypoint] Starting uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
