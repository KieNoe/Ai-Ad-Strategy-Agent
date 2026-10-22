import client from './client'
import type { ChunkRead } from './types'

/**
 * POST /knowledge/ingest：抓取并入库文档（后端第 9 章实现，当前调用会返回错误）。
 */
export async function ingestDocument(url: string): Promise<{ chunks_count: number }> {
  return client.post<{ chunks_count: number }>('/knowledge/ingest', { url })
}

/** GET /knowledge/search：检索知识库（后端第 9 章实现）。 */
export async function searchKnowledge(
  q: string,
  topK = 5,
): Promise<ChunkRead[]> {
  return client.get<ChunkRead[]>('/knowledge/search', { params: { q, top_k: topK } })
}
