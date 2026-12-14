from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置：全部通过环境变量 / .env 读取，绝不硬编码（见开发指南第 2 章约束 3）。"""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )

    app_name: str = "智能广告投放策略 Agent"
    api_v1_prefix: str = "/api/v1"

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    deepseek_temperature: float = 0.3
    deepseek_max_retries: int = 3
    # 单次回复上限，防止 JSON 被截断（8.1 排查方向 4）
    deepseek_max_tokens: int = 2000
    # 规划阶段模型：留空则与 deepseek_model 一致；复杂规划可切 deepseek-reasoner（8.3 混合模型）
    deepseek_planning_model: str = ""

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = "rootpass"
    mysql_db: str = "ad_agent"

    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    chroma_host: str = "localhost"
    chroma_port: int = 8001

    @property
    def database_url(self) -> str:
        """SQLAlchemy 同步连接串（MySQL + PyMySQL 驱动）。"""
        return (
            f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    """缓存单例，供 FastAPI 依赖注入使用（见 deps.py，第 4 章补充）。"""
    return Settings()
