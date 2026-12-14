"""混合检索（开发指南 9.1 / 9.4：BM25 + 向量余弦，归一化加权融合）。

- 向量检索：ChromaDB query（余弦距离 → 相似度 = 1 - distance）；
- 关键词检索：rank_bm25 对全量切片做 BM25（中文按字/词一元化切分）；
- 融合：两路分数各自 min-max 归一化后按权重相加（默认 0.5/0.5）；
- 支持按 platform 过滤；相同 (platform, audience, goal) 的上下文缓存到
  Redis（TTL 1 小时，见 8.3）。
"""

import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

from app.core.memory import get_memory
from app.rag.embedder import get_embedder
from app.rag.store import get_collection
from app.schemas.strategy import GenerateRequest

# 融合权重
DENSE_WEIGHT = 0.5
SPARSE_WEIGHT = 0.5

# 检索上下文缓存 TTL（秒，见 8.3）
CONTEXT_CACHE_TTL = 3600

# 中英文混合切分：连续英文/数字 + 单个中文字符
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")


@dataclass(frozen=True)
class RetrievedChunk:
    """检索结果切片。"""

    chroma_id: str
    document_id: int
    title: str
    platform: str
    content: str
    score: float


def _tokenize(text: str) -> list[str]:
    """BM25 切分（中文按字、英文数字按词）。"""
    return _TOKEN_PATTERN.findall(text.lower())


def _min_max_normalize(scores: dict[str, float]) -> dict[str, float]:
    """min-max 归一化到 [0, 1]；全常量时退化为 0 分（由另一路决定排序）。"""
    if not scores:
        return {}
    values = list(scores.values())
    lo, hi = min(values), max(values)
    if hi - lo < 1e-9:
        return {key: 0.0 for key in scores}
    return {key: (value - lo) / (hi - lo) for key, value in scores.items()}


class HybridRetriever:
    """BM25 + 向量混合检索器。"""

    def __init__(self) -> None:
        self._collection = get_collection()
        self._embedder = get_embedder()
        self._load_corpus()

    def _load_corpus(self) -> None:
        """从 ChromaDB 加载全量切片，构建 BM25 索引。"""
        payload = self._collection.get(include=["documents", "metadatas"])
        self._ids: list[str] = payload.get("ids", [])
        self._documents: list[str] = payload.get("documents") or []
        self._metadatas: list[dict] = payload.get("metadatas") or []
        self._bm25 = (
            BM25Okapi([_tokenize(doc) for doc in self._documents])
            if self._documents
            else None
        )

    async def retrieve(
        self, query: str, top_k: int = 5, platform: str | None = None
    ) -> list[RetrievedChunk]:
        """混合检索：BM25 与向量分数归一化加权融合，取 top_k。

        Args:
            query: 查询文本。
            top_k: 返回条数。
            platform: 可选平台过滤（metadata 精确匹配）。

        Returns:
            按融合分数降序的 RetrievedChunk 列表。
        """
        if not self._documents:
            return []

        candidates = [
            index
            for index, metadata in enumerate(self._metadatas)
            if platform is None or metadata.get("platform") == platform
        ]
        if not candidates:
            return []

        # 向量检索（在候选集内放大取样，保证融合覆盖率）
        dense_scores = await self._dense_scores(query, candidates, platform)
        # BM25 检索
        sparse_scores = self._sparse_scores(query, candidates)

        dense_norm = _min_max_normalize(dense_scores)
        sparse_norm = _min_max_normalize(sparse_scores)

        fused: list[tuple[float, int]] = []
        for index in candidates:
            score = DENSE_WEIGHT * dense_norm.get(
                self._ids[index], 0.0
            ) + SPARSE_WEIGHT * sparse_norm.get(index, 0.0)
            fused.append((score, index))
        fused.sort(key=lambda item: item[0], reverse=True)

        results: list[RetrievedChunk] = []
        for score, index in fused[:top_k]:
            if score <= 0:
                continue
            metadata = self._metadatas[index]
            results.append(
                RetrievedChunk(
                    chroma_id=self._ids[index],
                    document_id=int(metadata.get("document_id", 0)),
                    title=str(metadata.get("title", "")),
                    platform=str(metadata.get("platform", "general")),
                    content=self._documents[index],
                    score=round(score, 4),
                )
            )
        return results

    async def _dense_scores(
        self, query: str, candidates: list[int], platform: str | None
    ) -> dict[str, float]:
        """向量检索分数（chroma_id → 余弦相似度）。"""
        query_embedding = self._embedder.embed_query(query)
        n_results = min(max(len(candidates), top_k_guess(candidates)), len(self._documents))
        where = {"platform": platform} if platform else None
        payload = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            include=["distances"],
        )
        ids = (payload.get("ids") or [[]])[0]
        distances = (payload.get("distances") or [[]])[0]
        return {
            chroma_id: max(0.0, 1.0 - distance)
            for chroma_id, distance in zip(ids, distances)
        }

    def _sparse_scores(self, query: str, candidates: list[int]) -> dict[int, float]:
        """BM25 分数（候选集索引 → 分数）。"""
        if self._bm25 is None:
            return {}
        all_scores = self._bm25.get_scores(_tokenize(query))
        return {index: float(all_scores[index]) for index in candidates}

    async def get_context(self, request: GenerateRequest) -> str:
        """为生成请求检索政策上下文（带 Redis 缓存，供 Finalize 提示词注入）。

        缓存键：(platform, audience, goal)，TTL 1 小时（8.3）。
        """
        memory = get_memory()
        cache_key = _context_cache_key(request)
        cached = memory.get_json(cache_key)
        if cached is not None:
            return cached

        chunks = await self.retrieve(
            f"{request.platform} 广告投放政策 审核规则 {request.goal}",
            top_k=3,
            platform=request.platform,
        )
        context = "\n\n".join(
            f"【{chunk.title}】{chunk.content}" for chunk in chunks
        )
        memory.set_json(cache_key, context, ttl=CONTEXT_CACHE_TTL)
        return context


def top_k_guess(candidates: list[int]) -> int:
    """候选集较小时全量比较，否则取 30 条进入融合。"""
    return 30


def _context_cache_key(request: GenerateRequest) -> str:
    """政策上下文缓存键（8.3：相同 platform/audience/goal 复用）。"""
    return f"rag:context:{request.platform}:{request.audience}:{request.goal}"


_retriever: HybridRetriever | None = None


async def get_retriever() -> HybridRetriever:
    """进程级单例（语料在实例化时加载；入库后需调用 invalidate 刷新）。"""
    global _retriever
    if _retriever is None:
        _retriever = HybridRetriever()
    return _retriever


def invalidate_retriever() -> None:
    """重置检索器单例（新文档入库后调用，强制重载语料与 BM25 索引）。"""
    global _retriever
    _retriever = None


__all__ = [
    "HybridRetriever",
    "RetrievedChunk",
    "get_retriever",
    "invalidate_retriever",
]
