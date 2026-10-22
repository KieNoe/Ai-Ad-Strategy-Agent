import type { LogEntry } from '../store/useStrategyStore'

/**
 * 逐行解析 SSE 缓冲区，抛出完整事件。
 * 事件以空行分隔；每个事件包含 `event:` 与 `data:` 行。
 */
function parseSseChunk(buffer: string): {
  events: LogEntry[]
  rest: string
} {
  const events: LogEntry[] = []
  const blocks = buffer.split('\n\n')
  const rest = blocks.pop() ?? ''
  for (const block of blocks) {
    if (!block.trim()) continue
    let event: LogEntry['event'] = 'log'
    const dataLines: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) {
        event = line.slice(6).trim() as LogEntry['event']
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }
    events.push({ event, data: dataLines.join('\n') })
  }
  return { events, rest }
}

/**
 * 通过 fetch + ReadableStream 读取 SSE 流（EventSource 无法传 Authorization 头）。
 * @param response - POST /strategies/generate 返回的流式响应
 * @param onEvent - 每收到一个事件的回调
 */
export async function consumeSse(
  response: Response,
  onEvent: (entry: LogEntry) => void,
): Promise<void> {
  if (!response.body) {
    throw new Error('响应不包含数据流')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, rest } = parseSseChunk(buffer)
    buffer = rest
    for (const entry of events) onEvent(entry)
  }
}
