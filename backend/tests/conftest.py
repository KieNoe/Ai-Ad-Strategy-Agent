"""集成测试公共夹具。

使用真实 MySQL（docker-compose 提供，见开发指南 10.1：httpx.AsyncClient
+ asgi-lifespan 起 FastAPI app）；每个用例前后清空业务表保证隔离。
"""

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.deps import engine
from app.main import app

# 按 FK 子表优先顺序清空
_TABLES = ("execution_results", "tasks", "strategies", "users")


def _truncate_business_tables() -> None:
    """清空业务表数据（保留表结构）。"""
    with engine.begin() as conn:
        for table in _TABLES:
            conn.execute(text(f"DELETE FROM {table}"))


@pytest.fixture(autouse=True)
def clean_db():
    """每个用例前后清库，避免用例间相互污染。"""
    _truncate_business_tables()
    yield
    _truncate_business_tables()


@pytest.fixture
async def client():
    """带 lifespan 的 ASGI 测试客户端（base_url 仅为标识，不起真实网络）。"""
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
