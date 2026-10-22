import client from './client'
import type {
  ExecutionResult,
  GenerateRequest,
  Strategy,
  StrategyDetail,
} from './types'

/**
 * POST /strategies/generate：生成策略（SSE 流式）。
 * 注意：EventSource 无法携带 Authorization 头，必须用 fetch + ReadableStream
 * （见开发指南 6.2 与 12.4 踩坑记录），流解析见 utils/sse.ts。
 */
export async function generateStrategy(
  req: GenerateRequest,
  token: string | null,
): Promise<Response> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }
  return fetch('/api/v1/strategies/generate', {
    method: 'POST',
    headers,
    body: JSON.stringify(req),
  })
}

/** POST /strategies/{id}/execute：执行模拟投放 */
export async function executeStrategy(id: number): Promise<ExecutionResult> {
  return client.post<ExecutionResult>(`/strategies/${id}/execute`)
}

/** GET /strategies：历史列表分页 */
export async function listStrategies(
  page = 1,
  size = 20,
): Promise<Strategy[]> {
  return client.get<Strategy[]>('/strategies', { params: { page, size } })
}

/** GET /strategies/{id}：策略详情（含任务链与投放结果） */
export async function getStrategy(id: number): Promise<StrategyDetail> {
  return client.get<StrategyDetail>(`/strategies/${id}`)
}
