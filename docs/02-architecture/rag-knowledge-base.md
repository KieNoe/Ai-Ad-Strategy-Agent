# RAG知识库构建指南（大纲）

> **文档定位**：本文档从《智能广告投放策略生成与执行 Agent - AI Coding 开发指南》中独立提取，专注于 RAG（检索增强生成）模块的搭建细节。当前为大纲版本（v0.1），随项目第5阶段（RAG知识库）的推进逐步完善。
> 
> **相关源码路径**：`backend/app/rag/`

## 1. 概述

- **目标**：为 Agent 提供广告平台政策、审核规则等外部知识，减少模型幻觉，增强生成策略的合规性与准确性。
- **技术栈**：BGE-small-zh（嵌入模型） + ChromaDB（向量库） + rank_bm25（关键词） + DeepSeek（生成）
- **整体数据流**：`抓取公开政策页` → `清洗去噪` → `切片（512 token，重叠 50）` → `BGE-small-zh 嵌入` → `ChromaDB 存储` → `混合检索（BM25 + 向量）` → `重排取 top_k` → `拼进提示词`

## 2. 业务知识库搭建

### 2.1 数据来源与合规

- **来源**：各大广告平台（抖音、微信、微博、小红书等）公开的广告投放政策、审核规则页面。
- **合规约束**：抓取前检查目标站点的 `robots.txt` 与版权声明，仅用于学习/演示用途，避免侵权。
- **支持格式**：HTML 网页、PDF 政策文档等。

### 2.2 数据模型设计

- **业务表**（位于 `backend/app/models/`）：
  - `documents` 表：id, title, source_url, content, ingested_at
  - `chunks` 表：id, document_id, content, embedding_id（指向 ChromaDB 的向量ID）
- **向量库**：ChromaDB 负责存储向量与相似度检索（Docker 服务名 `chroma`，端口 8001）。

### 2.3 文档抓取与入库（Ingestion）

- **脚本位置**：`backend/app/rag/ingest.py`
- **核心功能**：
  - 支持单 URL 抓取与 sitemap 批量抓取。
  - HTML 清洗去噪（去除导航、广告、样式等无关内容）。
  - 调用切片与嵌入模块，事务性写入 MySQL 与 ChromaDB。
- **触发接口**：`POST /api/v1/knowledge/ingest`（请求体 `{url: string}`）

### 2.4 知识检索接口

- **查询接口**：`GET /api/v1/knowledge/search`（参数 `q`, `top_k`, `platform?`）
- **用途**：供前端知识库页面（`/knowledge`）进行检索测试与结果展示。

## 3. 切片策略

### 3.1 切片原则

- 保持语义完整性，避免将一个完整的政策条款或违规示例切分在不同块中。
- 适配嵌入模型（BGE-small-zh）的最佳输入长度。

### 3.2 参数配置

- **切片大小**：512 token
- **重叠长度**：50 token（避免边界信息丢失，提升召回完整性）

### 3.3 嵌入模型封装

- **模型**：BGE-small-zh（本地加载或 HuggingFace Transformers）
- **脚本位置**：`backend/app/rag/embedder.py`
- **职责**：文本块向量化、批量推理、向量维度管理。

### 3.4 向量存储配置

- **载体**：ChromaDB（`backend/app/rag/` 下配置客户端连接）
- **持久化**：配置 ChromaDB 持久化路径，注意 Docker 容器内写入权限（面试踩坑素材）。

## 4. 混合检索

### 4.1 检索架构

- **双路召回机制**：
  - **BM25 关键词检索**：基于 `rank_bm25` 库，精准匹配政策术语（如“违禁词”、“行业限制”、“资质要求”）。
  - **向量语义检索**：ChromaDB `query` 接口，处理自然语言表达的语义相似度。
- **融合策略**：对两路分数进行归一化（Min-Max），加权求和后排序。

### 4.2 过滤与重排

- **元数据过滤**：支持按 `platform`（平台）字段过滤，确保检索结果匹配当前投放渠道。
- **重排与截取**：取加权分数最高的 `top_k=5` 个 Chunk 返回。

### 4.3 检索结果注入 Prompt

- **注入位置**：`backend/app/core/prompt.py` 中的用户提示词模板。
- **拼接格式**：将检索到的 Chunk 内容拼接到用户请求中，附带来源引用（如 `【参考政策】{content} \n【来源】{source_url}`），便于后续追溯与前端展示。

## 5. 评估方法

### 5.1 评估指标

- **召回率@5 (Recall@5)**：期望命中的 Chunk 出现在前 5 名结果中的比例。**验收目标：≥ 70%**。
- **MRR (Mean Reciprocal Rank)**：第一个正确检索结果的排名倒数平均值，衡量排序质量。

### 5.2 标注集构建

- **文件位置**：`backend/tests/fixtures/rag_labels.json`
- **数据结构**：`{ "query": "投放减肥产品到抖音有什么限制？", "expected_chunk_ids": [101, 102] }`
- **覆盖场景**：需覆盖各平台（抖音、微信等）、各营销目标（awareness, conversion）的常见政策疑问。

### 5.3 评估脚本实现

- **脚本位置**：`backend/app/rag/evaluator.py`
- **逻辑**：读取标注集 → 调用 `retriever.py` 的混合检索 → 对比结果计算指标 → 输出文本/JSON 报告。

### 5.4 前端可视化

- **页面**：`frontend/src/pages/Knowledge.tsx`
- **功能**：提供检索测试输入框，展示匹配到的 Chunk 列表及相似度分数；可扩展展示评估指标历史。

## 6. 后续迭代方向（TODO）

- [ ] 引入 Query 改写模块（针对短 Query 扩展同义词，提升 BM25 召回）。
- [ ] 接入更精细的交叉编码器（Cross-Encoder）进行二次重排。
- [ ] 支持更多数据源（如本地 PDF/Word 报告上传解析）。
- [ ] 知识库版本管理与增量更新机制（避免全量重建）。

---

*大纲版本 v0.1 | 待完善项：各模块具体代码实现、参数调优记录、评估报表截图、Docker 部署权限踩坑记录*
