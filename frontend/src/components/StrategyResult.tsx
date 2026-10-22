import { Alert, Button, Card, Descriptions, Empty, Space, Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { AdCopy, ExecutionResult, StrategyJson } from '../api/types'
import { formatCount, formatMoney } from '../utils/format'
import { GOAL_LABELS, PLATFORM_LABELS } from '../utils/labels'

interface StrategyResultProps {
  strategy: StrategyJson | null
  execution: ExecutionResult | null
  executing: boolean
  onExecute: () => void
}

/** 创意文案表格列 */
const COPY_COLUMNS: ColumnsType<AdCopy> = [
  { title: '标题', dataIndex: 'title', key: 'title' },
  { title: '正文', dataIndex: 'body', key: 'body' },
  {
    title: 'CTA',
    dataIndex: 'cta',
    key: 'cta',
    render: (cta: string) => <Tag color="blue">{cta}</Tag>,
  },
]

/**
 * 策略结果渲染（开发指南 6.2）：Descriptions 概览 + 阶段/文案表格 + 预估效果，
 * 底部提供「确认执行」按钮提交模拟广告平台。
 */
export default function StrategyResult({
  strategy,
  execution,
  executing,
  onExecute,
}: StrategyResultProps) {
  if (!strategy) {
    return <Empty description="生成完成后，这里将展示结构化投放策略" />
  }

  return (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <Descriptions
        title="策略概览"
        bordered
        size="small"
        column={2}
        items={[
          { label: '投放平台', children: PLATFORM_LABELS[strategy.platform] },
          { label: '总预算', children: formatMoney(strategy.budget) },
          { label: '投放周期', children: `${strategy.duration_days} 天` },
          { label: '日均预算', children: formatMoney(strategy.daily_budget) },
          { label: '目标受众', children: strategy.audience },
          { label: '营销目标', children: GOAL_LABELS[strategy.goal] },
          { label: '约束条件', children: strategy.constraints ?? '无' },
          {
            label: '出价建议',
            children: `${strategy.bid_suggestion.mode} / 建议出价 ${formatMoney(strategy.bid_suggestion.suggested_bid)}`,
          },
        ]}
      />

      <Card title="预算分配（按阶段）" size="small">
        <Table
          size="small"
          rowKey="name"
          pagination={false}
          dataSource={strategy.phases.map((phase) => ({
            ...phase,
            budget_amount: strategy.budget * phase.budget_ratio,
          }))}
          columns={[
            { title: '阶段', dataIndex: 'name', key: 'name' },
            { title: '天数', dataIndex: 'days', key: 'days' },
            {
              title: '预算占比',
              dataIndex: 'budget_ratio',
              key: 'budget_ratio',
              render: (ratio: number) => `${(ratio * 100).toFixed(0)}%`,
            },
            {
              title: '预算金额',
              dataIndex: 'budget_amount',
              key: 'budget_amount',
              render: (amount: number) => formatMoney(amount),
            },
          ]}
        />
      </Card>

      <Card title="创意文案" size="small">
        <Table
          size="small"
          rowKey="title"
          pagination={false}
          dataSource={strategy.ad_copies}
          columns={COPY_COLUMNS}
        />
      </Card>

      <Descriptions
        title="效果预估"
        bordered
        size="small"
        column={3}
        items={[
          {
            label: '预估曝光',
            children: formatCount(strategy.performance_estimate.impressions_est),
          },
          {
            label: '预估 CTR',
            children: `${(strategy.performance_estimate.ctr_est * 100).toFixed(1)}%`,
          },
          {
            label: '预估 CPC',
            children: formatMoney(strategy.performance_estimate.cpc_est),
          },
        ]}
      />

      {execution ? (
        <Alert
          type="success"
          showIcon
          message="已在模拟广告平台执行"
          description={
            <span>
              计划 ID：{execution.mock_campaign_id}；曝光{' '}
              {formatCount(execution.impressions)}；点击{' '}
              {formatCount(execution.clicks)}；消耗 {formatMoney(execution.cost)}
            </span>
          }
        />
      ) : (
        <Button
          type="primary"
          onClick={onExecute}
          loading={executing}
          disabled={executing}
        >
          确认执行（模拟投放）
        </Button>
      )}
    </Space>
  )
}
