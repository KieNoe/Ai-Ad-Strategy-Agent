/** 枚举中文标签与状态元信息（与后端枚举值保持一致） */

import type { Goal, Platform, StrategyStatus } from '../api/types'

/** 平台中文名 */
export const PLATFORM_LABELS: Record<Platform, string> = {
  douyin: '抖音',
  wechat: '微信',
  weibo: '微博',
  xiaohongshu: '小红书',
}

/** 营销目标中文名 */
export const GOAL_LABELS: Record<Goal, string> = {
  awareness: '品牌认知',
  conversion: '转化',
  traffic: '流量',
}

/** 策略状态元信息（Tag 颜色 + 中文） */
export const STRATEGY_STATUS_META: Record<
  StrategyStatus,
  { color: string; label: string }
> = {
  draft: { color: 'default', label: '待确认' },
  confirmed: { color: 'blue', label: '已确认' },
  executed: { color: 'green', label: '已执行' },
  failed: { color: 'red', label: '失败' },
}

/** 知识库接口尚未上线时的友好提示（第 9 章接入） */
export const KNOWLEDGE_NOT_READY_MSG = '知识库接口将在第 9 章（RAG）上线后可用'
