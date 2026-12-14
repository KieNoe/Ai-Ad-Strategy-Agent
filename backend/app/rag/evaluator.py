"""召回评估（开发指南 9.3）：读取标注集计算召回率@5 与 MRR。

标注集格式（tests/fixtures/rag_labels.json）：
[
  {"query": "...", "relevant_titles": ["文档标题A", ...], "platform": "douyin"},
  ...
]

指标：
- Recall@5：期望文档在 top5 中被命中的比例（按 query 平均）；
- MRR：首个相关结果的倒数排名（按 query 平均）。
目标：Recall@5 ≥ 70%（9.3）。
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.rag.retriever import HybridRetriever


@dataclass(frozen=True)
class RagMetrics:
    """评估结果。"""

    total: int
    recall_at_5: float
    mrr: float
    per_query: list[dict]


def load_labels(path: str | Path) -> list[dict]:
    """读取标注集。"""
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


async def evaluate(
    retriever: HybridRetriever, labels: list[dict], top_k: int = 5
) -> RagMetrics:
    """在标注集上评估检索质量。"""
    per_query: list[dict] = []
    recall_sum = 0.0
    mrr_sum = 0.0

    for label in labels:
        query = label["query"]
        relevant = set(label.get("relevant_titles", []))
        platform = label.get("platform")
        chunks = await retriever.retrieve(query, top_k=top_k, platform=platform)
        hit_titles = [chunk.title for chunk in chunks if chunk.title in relevant]

        hits = len(set(hit_titles) & relevant)
        recall = hits / len(relevant) if relevant else 0.0
        recall_sum += recall

        reciprocal = 0.0
        for rank, chunk in enumerate(chunks, start=1):
            if chunk.title in relevant:
                reciprocal = 1.0 / rank
                break
        mrr_sum += reciprocal

        per_query.append(
            {
                "query": query,
                "relevant": sorted(relevant),
                "hit_titles": sorted(set(hit_titles)),
                f"recall@{top_k}": round(recall, 4),
                "rr": round(reciprocal, 4),
            }
        )

    total = len(labels) or 1
    return RagMetrics(
        total=len(labels),
        recall_at_5=recall_sum / total,
        mrr=mrr_sum / total,
        per_query=per_query,
    )


def format_report(metrics: RagMetrics, target_recall: float = 0.7) -> str:
    """渲染 Markdown 评估报告。"""
    verdict = "✅ 达标" if metrics.recall_at_5 >= target_recall else "❌ 未达标"
    lines = [
        "# RAG 检索评估报告（开发指南 9.3）",
        "",
        f"- 样本量：{metrics.total} 条查询",
        f"- **Recall@5：{metrics.recall_at_5:.1%}**（目标 ≥ {target_recall:.0%}）{verdict}",
        f"- MRR：{metrics.mrr:.3f}",
        "",
        "## 逐条结果",
        "",
        "| 查询 | 期望命中 | 实际命中 | Recall@5 | RR |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for row in metrics.per_query:
        lines.append(
            f"| {row['query']} | {'、'.join(row['relevant'])} "
            f"| {'、'.join(row['hit_titles']) or '—'} "
            f"| {row['recall@5']:.0%} | {row['rr']:.2f} |"
        )
    return "\n".join(lines)
