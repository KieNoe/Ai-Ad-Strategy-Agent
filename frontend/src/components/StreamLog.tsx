import { Empty, Tag } from 'antd'
import { useEffect, useRef } from 'react'
import type { LogEntry } from '../store/useStrategyStore'

interface StreamLogProps {
  logs: LogEntry[]
}

/** 事件 → 展示用标签 */
const EVENT_META: Record<LogEntry['event'], { color: string; label: string }> = {
  log: { color: 'blue', label: '思考' },
  task: { color: 'green', label: '工具' },
  result: { color: 'gold', label: '结果' },
  error: { color: 'red', label: '错误' },
}

/** 将日志 data（JSON 字符串）转为可读文本 */
function formatData(entry: LogEntry): string {
  try {
    const parsed: unknown = JSON.parse(entry.data)
    if (entry.event === 'log' && typeof parsed === 'object' && parsed !== null) {
      const message = (parsed as { message?: unknown }).message
      if (typeof message === 'string') return message
    }
    return JSON.stringify(parsed)
  } catch {
    return entry.data
  }
}

/**
 * SSE 流式日志面板（开发指南 6.2）：实时追加 Agent 思考过程与工具调用日志，
 * 自动滚动到底部。
 */
export default function StreamLog({ logs }: StreamLogProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  if (logs.length === 0) {
    return <Empty description="提交配置后，这里将实时展示 Agent 的思考过程" />
  }

  return (
    <div style={{ maxHeight: 420, overflowY: 'auto', paddingRight: 8 }}>
      {logs.map((entry, index) => (
        <div key={index} style={{ marginBottom: 8, lineHeight: 1.6 }}>
          <Tag color={EVENT_META[entry.event].color}>{EVENT_META[entry.event].label}</Tag>
          <span style={{ color: entry.event === 'error' ? '#cf1322' : undefined }}>
            {formatData(entry)}
          </span>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
