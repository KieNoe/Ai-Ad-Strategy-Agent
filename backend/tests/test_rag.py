"""RAG 知识库测试（开发指南第 9 章）。

覆盖：清洗/切片、本地语料入库、混合检索质量、召回率@5 验收（目标 ≥70%）、
工具层 RAG 接入。检索与评估需要 ChromaDB（docker-compose）与 BGE 模型
（首次运行自动下载约 100MB）。
"""

from pathlib import Path

import pytest

from app.core.tools import ToolContext, query_platform_policy
from app.rag.embedder import get_embedder
from app.rag.evaluator import evaluate, format_report, load_labels
from app.rag.ingest import chunk_text, clean_text, extract_text, ingest_file
from app.rag.retriever import get_retriever, invalidate_retriever
from app.rag.store import get_collection

FIXTURES = Path(__file__).parent / "fixtures"
POLICY_DOCS = FIXTURES / "policy_docs"
LABELS = FIXTURES / "rag_labels.json"

# RAG 测试需要 ChromaDB + BGE 模型：CI 中独立 job 运行（`-m rag`）
pytestmark = pytest.mark.rag


@pytest.fixture(scope="module")
def seeded_retriever():
    """模块级夹具：重建 Chroma 集合并入库全部语料（只执行一次）。"""
    get_collection(reset=True)
    for doc_path in sorted(POLICY_DOCS.glob("*.md")):
        ingest_file(doc_path)
    invalidate_retriever()
    yield
    invalidate_retriever()


# ---------- 清洗与切片（9.1） ----------


def test_clean_text_collapses_whitespace() -> None:
    """清洗：压缩空白、剔除零宽字符。"""
    raw = "规则一：\u200b不得使用  绝对化\t用语。\n\n\n规则二：需资质。"
    cleaned = clean_text(raw)
    assert "\u200b" not in cleaned
    assert "  " not in cleaned
    assert "\n\n\n" not in cleaned


def test_extract_text_from_html() -> None:
    """HTML 提取：标题 + 正文，去 script/style。"""
    html = """
    <html><head><title>测试政策页</title><style>.x{color:red}</style></head>
    <body><nav>导航噪音</nav><article><p>广告不得使用绝对化用语。</p>
    <script>var a = 1;</script></article></body></html>
    """
    title, text = extract_text(html)
    assert title == "测试政策页"
    assert "绝对化用语" in text
    assert "var a" not in text
    assert "导航噪音" not in text


def test_chunk_text_size_and_overlap() -> None:
    """切片：长度受控且相邻切片有重叠。"""
    text = "。".join(f"这是第{i}句用于测试切片长度的句子内容" for i in range(60)) + "。"
    chunks = chunk_text(text, chunk_size=200, overlap=30)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 200
    # 相邻切片应存在重叠片段
    overlap_found = any(
        chunks[i][-10:] in chunks[i + 1] for i in range(len(chunks) - 1)
    )
    assert overlap_found, "相邻切片应有重叠"


def test_chunk_text_short_input_single_chunk() -> None:
    """短文本返回单片。"""
    assert chunk_text("一句很短的话。") == ["一句很短的话。"]


def test_chunk_text_empty_input() -> None:
    """空输入返回空列表。"""
    assert chunk_text("   \n  ") == []


# ---------- 入库与检索 ----------


@pytest.mark.asyncio
async def test_ingest_file_creates_documents(seeded_retriever) -> None:
    """语料全部入库后 Chroma 中应存在记录。"""
    collection = get_collection()
    payload = collection.get(include=[])
    assert len(payload.get("ids", [])) >= 12


@pytest.mark.asyncio
async def test_retrieve_relevant_chunk(seeded_retriever) -> None:
    """相关查询应检索到对应文档。"""
    retriever = await get_retriever()
    chunks = await retriever.retrieve(
        "抖音 绝对化用语 违规词 审核规则", top_k=5, platform="douyin"
    )
    assert chunks, "应检索到结果"
    titles = [chunk.title for chunk in chunks]
    assert "抖音广告审核规则摘要" in titles
    assert all(chunk.platform == "douyin" for chunk in chunks)


@pytest.mark.asyncio
async def test_retrieve_platform_filter(seeded_retriever) -> None:
    """平台过滤：douyin 查询不应返回微博文档。"""
    retriever = await get_retriever()
    chunks = await retriever.retrieve(
        "微博 广告标识 标注规范", top_k=5, platform="weibo"
    )
    assert chunks
    assert all(chunk.platform == "weibo" for chunk in chunks)
    assert any("微博" in chunk.title for chunk in chunks)


@pytest.mark.asyncio
async def test_retrieve_empty_corpus(seeded_retriever) -> None:
    """空语料检索返回空列表（不抛异常）；测试后恢复语料供后续用例。"""
    get_collection(reset=True)
    invalidate_retriever()
    retriever = await get_retriever()
    assert await retriever.retrieve("任意查询", top_k=5) == []

    # 恢复语料（后续评估/工具用例依赖）
    for doc_path in sorted(POLICY_DOCS.glob("*.md")):
        ingest_file(doc_path)
    invalidate_retriever()


@pytest.mark.asyncio
async def test_knowledge_search_api(seeded_retriever, client) -> None:
    """GET /knowledge/search：经前端代理链路返回带分数的检索结果。"""
    resp = await client.post(
        "/api/v1/auth/register",
        json={"username": "rag_user", "password": "secret123"},
    )
    token = resp.json()["data"]["token"]

    resp = await client.get(
        "/api/v1/knowledge/search",
        params={"q": "抖音 绝对化用语", "top_k": 3, "platform": "douyin"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    results = resp.json()["data"]
    assert results, "应返回检索结果"
    assert all(item["score"] > 0 for item in results)
    assert any("抖音" in item["title"] for item in results)


# ---------- 召回评估（9.3） ----------


@pytest.mark.asyncio
async def test_evaluate_recall_at_5_above_target(seeded_retriever) -> None:
    """召回率@5 ≥ 70%（9.3 验收标准），报告输出到 docs/05-testing/。"""
    retriever = await get_retriever()
    labels = load_labels(LABELS)
    metrics = await evaluate(retriever, labels, top_k=5)
    report = format_report(metrics)
    report_path = (
        Path(__file__).resolve().parents[2] / "docs" / "05-testing" / "rag-evaluation-report.md"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    assert metrics.recall_at_5 >= 0.7, (
        f"Recall@5={metrics.recall_at_5:.1%} 未达标\n{report}"
    )


# ---------- 工具层接入 ----------


@pytest.mark.asyncio
async def test_query_platform_policy_uses_rag(seeded_retriever) -> None:
    """工具在有语料时走 RAG 并返回引用来源。"""
    result = await query_platform_policy({"platform": "douyin"}, ToolContext())
    assert result.get("source") == "rag"
    assert result["references"], "RAG 结果应带引用文档标题"
    assert "绝对化" in result["summary"] or "广告" in result["summary"]


@pytest.mark.asyncio
async def test_query_platform_policy_rag_context_reuse() -> None:
    """ctx.rag_context 已预检索时直接复用，不再实时检索。"""
    result = await query_platform_policy(
        {"platform": "wechat"},
        ToolContext(rag_context="【微信朋友圈广告投放规范摘要】预检索上下文"),
    )
    assert result["source"] == "rag"
    assert "预检索上下文" in result["summary"]


@pytest.mark.asyncio
async def test_query_platform_policy_static_fallback() -> None:
    """无 RAG 上下文且检索不可用时降级静态知识。"""
    from app.rag import retriever as retriever_module

    original = retriever_module.get_retriever

    async def broken_get_retriever():
        raise RuntimeError("模拟 Chroma 故障")

    retriever_module.get_retriever = broken_get_retriever
    try:
        result = await query_platform_policy({"platform": "douyin"}, ToolContext())
        assert result["source"] == "static"
        assert result["summary"]
    finally:
        retriever_module.get_retriever = original


# ---------- 嵌入器 ----------


def test_embedder_dim_and_similarity() -> None:
    """BGE 嵌入：维度 512，相似句对余弦高于无关句对。"""
    embedder = get_embedder()
    assert embedder.dim == 512
    vectors = embedder.embed_documents(
        ["抖音广告不得使用绝对化用语", "抖音广告违规词包括最第一", "今天的天气很好适合出门"]
    )
    sim_related = sum(a * b for a, b in zip(vectors[0], vectors[1]))
    sim_unrelated = sum(a * b for a, b in zip(vectors[0], vectors[2]))
    assert sim_related > sim_unrelated
