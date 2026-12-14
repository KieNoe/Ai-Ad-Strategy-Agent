"""知识库接口（开发指南 5.2 / 9.2：抓取入库 + 检索）。"""

from fastapi import APIRouter, Query

from app.deps import CurrentUser, DbSession
from app.rag.ingest import ingest_url
from app.rag.retriever import get_retriever, invalidate_retriever
from app.schemas.common import ApiResponse, ok
from app.schemas.knowledge import ChunkSearchResult, IngestRequest, IngestResponse

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.post("/ingest", response_model=ApiResponse[IngestResponse])
async def ingest(
    body: IngestRequest,
    db: DbSession,
    current_user: CurrentUser,
) -> ApiResponse[IngestResponse]:
    """抓取公开政策文档并入库（切片 + BGE 嵌入 + Chroma + MySQL）。"""
    result = await ingest_url(body.url)
    invalidate_retriever()  # 新文档入库后刷新检索器语料
    return ok(IngestResponse(chunks_count=result.chunks_count))


@router.get("/search", response_model=ApiResponse[list[ChunkSearchResult]])
async def search(
    current_user: CurrentUser,
    q: str = Query(min_length=1, description="查询词"),
    top_k: int = Query(default=5, ge=1, le=20),
    platform: str | None = Query(default=None),
) -> ApiResponse[list[ChunkSearchResult]]:
    """混合检索知识库（BM25 + 向量，见 9.4）。"""
    retriever = await get_retriever()
    chunks = await retriever.retrieve(q, top_k=top_k, platform=platform)
    return ok(
        [
            ChunkSearchResult(
                id=chunk.chroma_id,
                document_id=chunk.document_id,
                title=chunk.title,
                platform=chunk.platform,
                content=chunk.content,
                score=chunk.score,
            )
            for chunk in chunks
        ]
    )
