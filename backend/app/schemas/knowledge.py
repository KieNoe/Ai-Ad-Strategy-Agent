"""知识库接口 DTO（开发指南 5.2：/knowledge/ingest 与 /knowledge/search）。"""

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    """抓取入库请求：公开政策文档 URL。"""

    url: str = Field(min_length=1, max_length=500)


class IngestResponse(BaseModel):
    """入库结果。"""

    chunks_count: int


class ChunkSearchResult(BaseModel):
    """检索结果切片（含融合分数）。"""

    id: str
    document_id: int
    title: str
    platform: str
    content: str
    score: float
