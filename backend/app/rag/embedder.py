"""嵌入模型封装（开发指南 9.1：BGE-small-zh 嵌入）。

- 模型：BAAI/bge-small-zh-v1.5（中文语义检索，512 维）；
- 惰性单例：首次调用时才加载模型，避免导入即拉 torch；
- 查询侧使用 BGE 的查询指令前缀（v1.5 规范，提升检索效果）。
"""

from functools import lru_cache

from sentence_transformers import SentenceTransformer

MODEL_NAME = "BAAI/bge-small-zh-v1.5"

# BGE v1.5 检索任务的查询侧指令（文档侧不加）
QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


class Embedder:
    """BGE-small-zh 嵌入器：文档 / 查询双入口。"""

    def __init__(self, model_name: str = MODEL_NAME) -> None:
        self._model = SentenceTransformer(model_name)

    @property
    def dim(self) -> int:
        """向量维度（512）。"""
        return self._model.get_embedding_dimension()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量嵌入文档文本（已做 L2 归一化，余弦相似度即点积）。"""
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        """嵌入查询文本（带 BGE 查询指令前缀）。"""
        vector = self._model.encode(
            [QUERY_INSTRUCTION + text], normalize_embeddings=True
        )[0]
        return vector.tolist()


@lru_cache
def get_embedder() -> Embedder:
    """进程级单例（模型仅加载一次）。"""
    return Embedder()
