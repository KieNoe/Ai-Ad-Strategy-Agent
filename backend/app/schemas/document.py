from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    """文档入库 DTO：`content` 为抓取清洗后的政策原文。"""

    title: str = Field(min_length=1, max_length=255)
    source_url: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=1)


class DocumentRead(BaseModel):
    """文档读取 DTO：不含大字段 content，避免列表查询过重。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    source_url: str
    ingested_at: datetime


class ChunkRead(BaseModel):
    """切片读取 DTO：`embedding_id` 指向 ChromaDB 向量记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    content: str
    embedding_id: str | None = None
