/** 前后端共享类型（与后端 Pydantic DTO / JSON Schema 契约一致，见开发指南 5.1-5.3） */

/** 投放平台枚举 */
export type Platform = 'douyin' | 'wechat' | 'weibo' | 'xiaohongshu'

/** 营销目标枚举 */
export type Goal = 'awareness' | 'conversion' | 'traffic'

/** 策略生成请求体（与后端 JSON Schema 契约一致，见开发指南 5.3） */
export interface GenerateRequest {
  platform: Platform
  budget: number
  duration_days: number
  audience: string
  goal: Goal
  constraints?: string
}

/** 策略状态 */
export type StrategyStatus = 'draft' | 'confirmed' | 'executed' | 'failed'

/** 投放阶段（预算分配） */
export interface StrategyPhase {
  name: string
  days: number
  budget_ratio: number
}

/** 广告创意文案 */
export interface AdCopy {
  title: string
  body: string
  cta: string
}

/** Agent 生成的结构化策略 JSON（raw_json 内容） */
export interface StrategyJson {
  platform: Platform
  budget: number
  duration_days: number
  audience: string
  goal: Goal
  constraints: string | null
  daily_budget: number
  phases: StrategyPhase[]
  ad_copies: AdCopy[]
  bid_suggestion: { mode: string; suggested_bid: number }
  performance_estimate: {
    impressions_est: number
    ctr_est: number
    cpc_est: number
  }
}

/** 策略记录（后端 Strategy DTO；budget 为 Decimal，JSON 中以字符串传输） */
export interface Strategy {
  id: number
  user_id: number
  goal_text: string
  platform: Platform
  budget: string
  audience: string
  raw_json: StrategyJson | null
  status: StrategyStatus
  created_at: string
}

/** Agent 任务步骤（tasks 表） */
export interface Task {
  id: number
  step_name: string
  tool_name: string | null
  input_json: Record<string, unknown> | null
  output_json: Record<string, unknown> | null
  latency_ms: number | null
  /** LLM 步骤的 token 用量（仅 llm_plan/llm_finalize 有值，见 8.3） */
  prompt_tokens: number | null
  completion_tokens: number | null
  status: string
}

/** 策略详情：含任务链与模拟投放结果 */
export interface StrategyDetail extends Strategy {
  tasks: Task[]
  execution_result: ExecutionResult | null
}

/** 模拟投放结果（cost 为 Decimal 字符串） */
export interface ExecutionResult {
  id: number
  strategy_id: number
  mock_campaign_id: string
  impressions: number
  clicks: number
  cost: string
  status: string
}

/** 用户信息（脱敏，不含密码） */
export interface UserRead {
  id: number
  username: string
  created_at: string
}

/** 注册/登录响应（5.2） */
export interface TokenResponse {
  token: string
  user: UserRead
}

/** SSE `event: result` 事件数据 */
export interface GenerateResultEvent {
  strategy_id: number
  strategy: StrategyJson
}

/** 知识库检索结果（/knowledge/search 返回，见 5.2/9.4） */
export interface ChunkSearchResult {
  id: string
  document_id: number
  title: string
  platform: string
  content: string
  score: number
}

/** 后端统一响应格式（见开发指南 5.1） */
export interface ApiResponse<T> {
  code: number
  data: T
  msg: string
}
