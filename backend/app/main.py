"""FastAPI 应用入口：路由挂载、统一异常处理、CORS（见开发指南 5.1）。"""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import api_router
from app.config import get_settings
from app.core.exceptions import AppError
from app.schemas.common import err

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="自然语言投放目标 → AI Agent 规划 → 结构化投放策略 → 模拟广告平台执行",
)

# 开发期前端独立访问 8000 时允许跨域（vite 代理同源场景不受影响）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """健康检查（里程碑 1 验收：curl localhost:8000/health 返回 ok）。"""
    return {"status": "ok"}


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """业务异常 → 统一 `{code, data, msg}` 格式（5.1 错误码）。"""
    return JSONResponse(
        status_code=exc.http_status,
        content=err(exc.msg, exc.code).model_dump(mode="json"),
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """HTTP 异常（含 HTTPBearer 的 401）→ 统一格式。"""
    return JSONResponse(
        status_code=exc.status_code,
        content=err(str(exc.detail), exc.status_code).model_dump(mode="json"),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Pydantic 校验失败 → 422 统一格式，详情放 data 便于前端定位字段。"""
    return JSONResponse(
        status_code=422,
        content=err(
            "参数校验失败", 422, data=jsonable_encoder(exc.errors())
        ).model_dump(mode="json"),
    )
