import { create } from 'zustand'
import type { ExecutionResult, StrategyJson } from '../api/types'

/** SSE 日志条目 */
export interface LogEntry {
  event: 'log' | 'task' | 'result' | 'error'
  data: string
}

/** 当前生成的策略（id + 结构化 JSON） */
export interface CurrentStrategy {
  id: number
  json: StrategyJson
}

/** 策略生成相关全局状态（避免 prop drilling，见开发指南 6.2） */
export interface StrategyState {
  currentStrategy: CurrentStrategy | null
  logs: LogEntry[]
  loading: boolean
  executing: boolean
  execution: ExecutionResult | null
  setCurrentStrategy: (strategy: CurrentStrategy | null) => void
  appendLog: (entry: LogEntry) => void
  clearLogs: () => void
  setLoading: (loading: boolean) => void
  setExecuting: (executing: boolean) => void
  setExecution: (execution: ExecutionResult | null) => void
}

/** Zustand store：currentStrategy / logs[] / loading / execution */
export const useStrategyStore = create<StrategyState>((set) => ({
  currentStrategy: null,
  logs: [],
  loading: false,
  executing: false,
  execution: null,
  setCurrentStrategy: (strategy) => set({ currentStrategy: strategy }),
  appendLog: (entry) => set((state) => ({ logs: [...state.logs, entry] })),
  clearLogs: () => set({ logs: [] }),
  setLoading: (loading) => set({ loading }),
  setExecuting: (executing) => set({ executing }),
  setExecution: (execution) => set({ execution }),
}))
