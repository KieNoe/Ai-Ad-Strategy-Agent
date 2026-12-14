"""API 路由聚合：统一挂载到 `/api/v1`（在 app.main 中加前缀）。"""

from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.knowledge import router as knowledge_router
from app.api.strategy import router as strategy_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(strategy_router)
api_router.include_router(knowledge_router)
