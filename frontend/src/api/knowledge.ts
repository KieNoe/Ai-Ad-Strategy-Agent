import client from './client'
import type { ChunkSearchResult } from './types'

/**
 * POST /knowledge/ingest：抓取并入库文档（开发指南 5.2/9.2）。
 */
export async function ingestDocument(url: string): Promise<{ chunks_count: number }> {
  return client.post<{ chunks_count: number }>('/knowledge/ingest', { url })
}

/** GET /knowledge/search：混合检索知识库（BM25 + 向量，见 9.4）。 */
export async function searchKnowledge(
  q: string,
  topK = 5,
): Promise<ChunkSearchResult[]> {
  return client.get<ChunkSearchResult[]>('/knowledge/search', {
    params: { q, top_k: topK },
  })
}
