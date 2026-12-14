import { describe, expect, it } from 'vitest'
import { consumeSse } from './sse'
import type { LogEntry } from '../store/useStrategyStore'

/** 构造包含分块 SSE 文本的 Response（模拟网络分片到达） */
function makeResponse(chunks: string[]): Response {
  const encoder = new TextEncoder()
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk))
      }
      controller.close()
    },
  })
  return new Response(stream)
}

describe('consumeSse', () => {
  it('逐块解析 event/data 并回调', async () => {
    const response = makeResponse([
      'event: log\ndata: {"message": "规划中"}\n\n',
      'event: task\ndata: {"step_name": "x"}\n\n',
      'event: result\ndata: {"strategy_id": 1}\n',
      '\n',
    ])
    const events: LogEntry[] = []
    await consumeSse(response, (entry) => events.push(entry))

    expect(events).toHaveLength(3)
    expect(events[0]).toEqual({ event: 'log', data: '{"message": "规划中"}' })
    expect(events[1].event).toBe('task')
    expect(events[2].data).toBe('{"strategy_id": 1}')
  })

  it('跨块边界的事件也能正确拼接', async () => {
    const response = makeResponse([
      'event: log\nda',
      'ta: {"message": "跨块"}\n\nev',
      'ent: result\ndata: {"ok": true}\n\n',
    ])
    const events: LogEntry[] = []
    await consumeSse(response, (entry) => events.push(entry))

    expect(events).toHaveLength(2)
    expect(events[0].data).toBe('{"message": "跨块"}')
    expect(events[1]).toEqual({ event: 'result', data: '{"ok": true}' })
  })

  it('多行 data 合并为一条', async () => {
    const response = makeResponse([
      'event: log\ndata: line1\ndata: line2\n\n',
    ])
    const events: LogEntry[] = []
    await consumeSse(response, (entry) => events.push(entry))
    expect(events[0].data).toBe('line1\nline2')
  })

  it('无 body 的响应抛错', async () => {
    const response = new Response(null)
    await expect(consumeSse(response, () => {})).rejects.toThrow('数据流')
  })
})
