"""RAG 知识库包：抓取入库、嵌入、混合检索、召回评估（开发指南第 9 章）。"""

from app.rag.ingest import ingest_document, ingest_file, ingest_url
from app.rag.retriever import HybridRetriever, RetrievedChunk, get_retriever

__all__ = [
    "HybridRetriever",
    "RetrievedChunk",
    "get_retriever",
    "ingest_document",
    "ingest_file",
    "ingest_url",
]
