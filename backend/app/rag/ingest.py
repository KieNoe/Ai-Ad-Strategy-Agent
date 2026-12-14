"""文档抓取与切片（开发指南 9.1 / 9.2）。

数据流：抓取公开政策页 → 清洗去噪 → 切片（约 512 token，重叠 50）→ BGE 嵌入
→ ChromaDB 存储 + MySQL documents/chunks 落库。

合规要求（9.2）：抓取前检查 robots.txt；语料仅用于学习用途。
中文场景 1 token ≈ 1 字符（bge-small-zh 为字级 BERT 词表），因此按字符切片，
并在句子边界处断开，避免截断语义。
"""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select

from app.deps import SessionLocal
from app.models import Chunk, Document
from app.rag.embedder import get_embedder
from app.rag.store import get_collection

# 切片参数（9.1：512 token，重叠 50；中文按字符近似）
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

# HTML 中需要剔除的噪音标签
_NOISE_TAGS = ("script", "style", "nav", "footer", "header", "noscript", "form")


@dataclass(frozen=True)
class IngestResult:
    """入库结果统计。"""

    document_id: int
    chunks_count: int


# ---------- 抓取 ----------


def _robots_allows_sync(url: str) -> bool:
    """同步检查 robots.txt 是否允许抓取该 URL（仅支持 User-agent: * 的简单规则）。"""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        response = httpx.get(robots_url, timeout=10, follow_redirects=True)
        if response.status_code >= 400:
            return True  # 无 robots.txt 视为允许（并已在日志层面可观测）
        path = parsed.path or "/"
        allowed = True
        in_star_block = False
        for raw_line in response.text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            lower = line.lower()
            if lower.startswith("user-agent:"):
                in_star_block = lower.split(":", 1)[1].strip() == "*"
            elif in_star_block and lower.startswith(("allow:", "disallow:")):
                rule = line.split(":", 1)[1].strip()
                if rule and path.startswith(rule):
                    allowed = lower.startswith("allow:")
        return allowed
    except httpx.HTTPError:
        return True


async def fetch_url(url: str) -> str:
    """抓取网页 HTML（遵守 robots.txt）。"""
    if not _robots_allows_sync(url):
        raise ValueError(f"robots.txt 禁止抓取该地址：{url}")
    async with httpx.AsyncClient(
        timeout=15, follow_redirects=True, headers={"User-Agent": "AdStrategyAgentEduBot/1.0"}
    ) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.text


# ---------- 清洗 ----------


def extract_text(html: str) -> tuple[str, str]:
    """从 HTML 提取标题与正文文本（去脚本/样式/导航等噪音）。"""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_NOISE_TAGS):
        tag.decompose()
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text("\n")
    return title, clean_text(text)


def clean_text(text: str) -> str:
    """清洗去噪：压缩空白行、去除零宽字符。"""
    text = text.replace("\u200b", "").replace("\ufeff", "")
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


# ---------- 切片 ----------


_SENTENCE_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*|\n+")


def chunk_text(
    text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[str]:
    """按句子边界贪心切片，相邻切片保留 overlap 字符重叠。

    Args:
        text: 清洗后的正文。
        chunk_size: 目标切片长度（字符，≈512 token）。
        overlap: 相邻切片重叠长度（字符）。

    Returns:
        非空切片列表；文本短于 chunk_size 时返回单片。
    """
    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    if not sentences:
        return []

    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        # 超长单句按 chunk_size 硬切
        while len(sentence) > chunk_size:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:chunk_size])
            sentence = sentence[chunk_size - overlap :]
        if len(current) + len(sentence) <= chunk_size:
            current += sentence
        else:
            chunks.append(current)
            current = current[-overlap:] + sentence if overlap else sentence
    if current.strip():
        chunks.append(current)
    return [c for c in (chunk.strip() for chunk in chunks) if c]


# ---------- 入库 ----------


def _infer_platform(url: str, title: str) -> str:
    """从 URL/标题推断平台（用于检索过滤；无法识别时标为 general）。"""
    lowered = f"{url} {title}".lower()
    for platform in ("douyin", "wechat", "weibo", "xiaohongshu"):
        if platform in lowered:
            return platform
    if "抖音" in lowered:
        return "douyin"
    if "微信" in lowered:
        return "wechat"
    if "微博" in lowered:
        return "weibo"
    if "小红书" in lowered:
        return "xiaohongshu"
    return "general"


def ingest_document(
    title: str, source_url: str, content: str, platform: str | None = None
) -> IngestResult:
    """将一篇文档切片、嵌入并写入 ChromaDB + MySQL。

    Args:
        title: 文档标题。
        source_url: 来源 URL（本地种子可用占位 URL）。
        content: 清洗后的正文。
        platform: 平台标识（缺省自动推断）。

    Returns:
        IngestResult（document_id 与切片数）。
    """
    chunks = chunk_text(content)
    if not chunks:
        raise ValueError("文档内容为空或清洗后无有效切片")

    platform = platform or _infer_platform(source_url, title)
    embedder = get_embedder()
    embeddings = embedder.embed_documents(chunks)
    collection = get_collection()

    with SessionLocal() as db:
        document = Document(title=title, source_url=source_url, content=content)
        db.add(document)
        db.flush()  # 获取 document.id

        chroma_ids: list[str] = []
        chunk_rows: list[Chunk] = []
        for index, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            chroma_id = f"doc{document.id}_chunk{index}"
            chroma_ids.append(chroma_id)
            chunk_rows.append(
                Chunk(
                    document_id=document.id,
                    content=chunk,
                    embedding_id=chroma_id,
                )
            )
        collection.add(
            ids=chroma_ids,
            embeddings=embeddings,
            documents=chunks,
            metadatas=[
                {
                    "document_id": document.id,
                    "platform": platform,
                    "title": title,
                    "chunk_index": index,
                }
                for index in range(len(chunks))
            ],
        )
        db.add_all(chunk_rows)
        db.commit()
        return IngestResult(document_id=document.id, chunks_count=len(chunks))


async def ingest_url(url: str) -> IngestResult:
    """抓取 URL 并入库（9.2 单 URL 抓取入口）。"""
    html = await fetch_url(url)
    title, text = extract_text(html)
    if not text:
        raise ValueError(f"页面无可提取正文：{url}")
    return ingest_document(title=title, source_url=url, content=text)


def ingest_file(path: str | Path) -> IngestResult:
    """从本地 Markdown 文件入库（测试种子/离线语料）。

    文件头可选 front matter：title / source_url / platform。
    """
    raw = Path(path).read_text(encoding="utf-8")
    title, source_url, platform, content = _parse_markdown(raw)
    return ingest_document(
        title=title, source_url=source_url, content=content, platform=platform
    )


def _parse_markdown(raw: str) -> tuple[str, str, str | None, str]:
    """解析带 front matter 的 Markdown 语料文件。"""
    title, source_url, platform = "", "", None
    content = raw
    if raw.startswith("---"):
        _, fm, content = raw.split("---", 2)
        for line in fm.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key, value = key.strip().lower(), value.strip()
            if key == "title":
                title = value
            elif key in ("source_url", "url"):
                source_url = value
            elif key == "platform":
                platform = value
    if not title:
        title = content.strip().splitlines()[0].lstrip("# ").strip() or "未命名文档"
    if not source_url:
        source_url = f"local://{title}"
    return title, source_url, platform, content.strip()


def list_documents() -> list[Document]:
    """列出已入库文档（知识库管理页使用）。"""
    with SessionLocal() as db:
        return list(db.scalars(select(Document).order_by(Document.id.desc())))
