import { describe, expect, it } from 'vitest'
import { formatCount, formatDateTime, formatMoney } from './format'

/** 格式化工具测试（开发指南 10.1：前端工具函数） */

describe('formatMoney', () => {
  it('格式化 Decimal 字符串为人民币', () => {
    expect(formatMoney('10000')).toBe('¥10,000.00')
    expect(formatMoney('2092.5')).toBe('¥2,092.50')
  })

  it('兼容数字入参', () => {
    expect(formatMoney(100)).toBe('¥100.00')
  })

  it('非法值返回占位符', () => {
    expect(formatMoney('abc')).toBe('-')
    expect(formatMoney('')).toBe('-')
  })
})

describe('formatDateTime', () => {
  it('格式化 ISO 时间', () => {
    expect(formatDateTime('2026-10-22T12:17:00')).toBe('2026-10-22 12:17')
  })

  it('非法时间原样返回', () => {
    expect(formatDateTime('not-a-date')).toBe('not-a-date')
  })
})

describe('formatCount', () => {
  it('千分位整数', () => {
    expect(formatCount(100000)).toBe('100,000')
    expect(formatCount(0)).toBe('0')
  })
})
