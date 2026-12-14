"""ChromaDB 存储访问（开发指南 1.4 rag 层 / 9.1）。

集合：`ad_policies`，每条记录 metadata 含 document_id / platform / title / chunk_index。
地址从环境变量读取（CHROMA_HOST/CHROMA_PORT，本地开发指向 docker 映射端口）。
"""

import chromadb

from app.config import get_settings

settings = get_settings()

COLLECTION_NAME = "ad_policies"


def get_chroma_client() -> chromadb.HttpClient:
    """获取 ChromaDB HTTP 客户端（docker-compose 中的 chroma 服务）。"""
    return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)


def get_collection(reset: bool = False):
    """获取（或重建）政策向量集合。

    Args:
        reset: True 时先删除旧集合（测试/重建索引用）。
    """
    client = get_chroma_client()
    if reset:
        try:
            client.delete_collection(COLLECTION_NAME)
        except chromadb.errors.NotFoundError:
            pass
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )
