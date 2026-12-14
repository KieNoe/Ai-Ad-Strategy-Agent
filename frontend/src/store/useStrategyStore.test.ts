import { act } from 'react'
import { beforeEach, describe, expect, it } from 'vitest'
import type { ExecutionResult, StrategyJson } from '../api/types'
import { useStrategyStore, type CurrentStrategy } from './useStrategyStore'

/** Zustand store 测试（开发指南 10.1：状态管理逻辑） */

describe('useStrategyStore', () => {
  beforeEach(() => {
    act(() => {
      useStrategyStore.getState().clearLogs()
      useStrategyStore.getState().setCurrentStrategy(null)
      useStrategyStore.getState().setExecution(null)
      useStrategyStore.getState().setLoading(false)
      useStrategyStore.getState().setExecuting(false)
    })
  })

  it('追加日志且不清空旧日志', () => {
    act(() => {
      useStrategyStore.getState().appendLog({ event: 'log', data: '第一条' })
      useStrategyStore.getState().appendLog({ event: 'task', data: '第二条' })
    })
    expect(useStrategyStore.getState().logs).toHaveLength(2)
    expect(useStrategyStore.getState().logs[1].event).toBe('task')
  })

  it('clearLogs 清空日志', () => {
    act(() => {
      useStrategyStore.getState().appendLog({ event: 'log', data: 'x' })
      useStrategyStore.getState().clearLogs()
    })
    expect(useStrategyStore.getState().logs).toHaveLength(0)
  })

  it('设置当前策略与执行结果', () => {
    const json: StrategyJson = {
      platform: 'douyin',
      budget: 10000,
      duration_days: 10,
      audience: '白领',
      goal: 'conversion',
      constraints: null,
      daily_budget: 1000,
      phases: [],
      ad_copies: [],
      bid_suggestion: { mode: 'oCPM', suggested_bid: 80 },
      performance_estimate: { impressions_est: 1, ctr_est: 0.02, cpc_est: 1.2 },
    }
    const strategy: CurrentStrategy = { id: 1, json }
    const execution: ExecutionResult = {
      id: 1,
      strategy_id: 1,
      mock_campaign_id: 'mock_1',
      impressions: 100,
      clicks: 2,
      cost: '2.4',
      status: 'running',
    }

    act(() => {
      useStrategyStore.getState().setCurrentStrategy(strategy)
      useStrategyStore.getState().setExecution(execution)
    })
    expect(useStrategyStore.getState().currentStrategy?.id).toBe(1)
    expect(useStrategyStore.getState().execution?.mock_campaign_id).toBe('mock_1')
  })

  it('loading / executing 状态切换', () => {
    act(() => {
      useStrategyStore.getState().setLoading(true)
      useStrategyStore.getState().setExecuting(true)
    })
    expect(useStrategyStore.getState().loading).toBe(true)
    expect(useStrategyStore.getState().executing).toBe(true)
  })
})
