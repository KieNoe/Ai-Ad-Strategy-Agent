import { Alert, Button, Card, Descriptions, Drawer, Select, Space, Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useEffect, useState } from 'react'
import { getStrategy, listStrategies } from '../api/strategy'
import type { Platform, Strategy, StrategyDetail, StrategyStatus, Task } from '../api/types'
import { PLATFORM_LABELS, STRATEGY_STATUS_META } from '../utils/labels'
import { formatDateTime, formatMoney } from '../utils/format'

/** 平台筛选项 */
const PLATFORM_FILTERS: { value: Platform | 'all'; label: string }[] = [
  { value: 'all', label: '全部平台' },
  ...(Object.keys(PLATFORM_LABELS) as Platform[]).map((p) => ({
    value: p,
    label: PLATFORM_LABELS[p],
  })),
]

/** 状态筛选项 */
const STATUS_FILTERS: { value: StrategyStatus | 'all'; label: string }[] = [
  { value: 'all', label: '全部状态' },
  ...(Object.keys(STRATEGY_STATUS_META) as StrategyStatus[]).map((s) => ({
    value: s,
    label: STRATEGY_STATUS_META[s].label,
  })),
]

/** 列表列定义 */
const COLUMNS: ColumnsType<Strategy> = [
  { title: 'ID', dataIndex: 'id', key: 'id', width: 70 },
  {
    title: '平台',
    dataIndex: 'platform',
    key: 'platform',
    width: 90,
    render: (platform: Platform) => PLATFORM_LABELS[platform],
  },
  {
    title: '投放目标',
    dataIndex: 'goal_text',
    key: 'goal_text',
    ellipsis: true,
  },
  {
    title: '预算',
    dataIndex: 'budget',
    key: 'budget',
    width: 120,
    render: (budget: string) => formatMoney(budget),
  },
  {
    title: '状态',
    dataIndex: 'status',
    key: 'status',
    width: 90,
    render: (status: StrategyStatus) => {
      const meta = STRATEGY_STATUS_META[status]
      return <Tag color={meta.color}>{meta.label}</Tag>
    },
  },
  {
    title: '创建时间',
    dataIndex: 'created_at',
    key: 'created_at',
    width: 160,
    render: (iso: string) => formatDateTime(iso),
  },
]

/**
 * 历史记录页（路由 `/history`，开发指南 6.1）：策略列表 + 平台/状态筛选 + 详情抽屉。
 */
export default function History() {
  const [list, setList] = useState<Strategy[]>([])
  const [loading, setLoading] = useState(false)
  const [platform, setPlatform] = useState<Platform | 'all'>('all')
  const [status, setStatus] = useState<StrategyStatus | 'all'>('all')

  const [detailOpen, setDetailOpen] = useState(false)
  const [detail, setDetail] = useState<StrategyDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  /** 拉取列表（后端暂无 total 字段，取一页后前端分页，见 5.2 契约） */
  useEffect(() => {
    void loadList()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const loadList = async () => {
    setLoading(true)
    try {
      const data = await listStrategies(1, 100)
      setList(data)
    } finally {
      setLoading(false)
    }
  }

  /** 打开详情抽屉：按 id 拉取含任务链的详情 */
  const openDetail = async (id: number) => {
    setDetailOpen(true)
    setDetailLoading(true)
    setDetail(null)
    try {
      setDetail(await getStrategy(id))
    } finally {
      setDetailLoading(false)
    }
  }

  const filtered = list.filter(
    (item) =>
      (platform === 'all' || item.platform === platform) &&
      (status === 'all' || item.status === status),
  )

  return (
    <Card
      title="历史策略"
      extra={
        <Space>
          <Select
            value={platform}
            options={PLATFORM_FILTERS}
            onChange={setPlatform}
            style={{ width: 120 }}
          />
          <Select
            value={status}
            options={STATUS_FILTERS}
            onChange={setStatus}
            style={{ width: 110 }}
          />
          <Button onClick={() => { setPlatform('all'); setStatus('all') }}>重置</Button>
        </Space>
      }
    >
      <Table<Strategy>
        rowKey="id"
        loading={loading}
        columns={[
          ...COLUMNS,
          {
            title: '操作',
            key: 'action',
            width: 80,
            render: (_, record) => (
              <Button type="link" size="small" onClick={() => void openDetail(record.id)}>
                详情
              </Button>
            ),
          },
        ]}
        dataSource={filtered}
        pagination={{ pageSize: 10, showSizeChanger: false }}
      />

      <Drawer
        title={detail ? `策略 #${detail.id} 详情` : '策略详情'}
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        width={560}
        loading={detailLoading}
      >
        {detail && (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Descriptions
              bordered
              size="small"
              column={2}
              items={[
                { label: '投放目标', children: detail.goal_text },
                { label: '平台', children: PLATFORM_LABELS[detail.platform] },
                { label: '预算', children: formatMoney(detail.budget) },
                { label: '受众', children: detail.audience },
                {
                  label: '状态',
                  children: (
                    <Tag color={STRATEGY_STATUS_META[detail.status].color}>
                      {STRATEGY_STATUS_META[detail.status].label}
                    </Tag>
                  ),
                },
                { label: '创建时间', children: formatDateTime(detail.created_at) },
              ]}
            />

            <Card title="Agent 任务链" size="small">
              <Table
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={detail.tasks}
                columns={[
                  { title: '步骤', dataIndex: 'step_name', key: 'step_name' },
                  { title: '工具', dataIndex: 'tool_name', key: 'tool_name', render: (v: string | null) => v ?? '-' },
                  {
                    title: '耗时',
                    dataIndex: 'latency_ms',
                    key: 'latency_ms',
                    render: (v: number | null) => (v === null ? '-' : `${v} ms`),
                  },
                  {
                    title: 'Token',
                    key: 'tokens',
                    render: (_, task: Task) =>
                      task.prompt_tokens === null || task.completion_tokens === null ? (
                        '-'
                      ) : (
                        <span>{`${task.prompt_tokens} / ${task.completion_tokens}`}</span>
                      ),
                  },
                  {
                    title: '状态',
                    dataIndex: 'status',
                    key: 'status',
                    render: (v: string) => <Tag color={v === 'success' ? 'green' : 'red'}>{v}</Tag>,
                  },
                ]}
              />
            </Card>

            {detail.execution_result && (
              <Alert
                type="info"
                showIcon
                message="模拟投放结果"
                description={
                  <span>
                    计划 {detail.execution_result.mock_campaign_id}；曝光{' '}
                    {detail.execution_result.impressions.toLocaleString('zh-CN')}；点击{' '}
                    {detail.execution_result.clicks.toLocaleString('zh-CN')}；消耗{' '}
                    {formatMoney(detail.execution_result.cost)}
                  </span>
                }
              />
            )}
          </Space>
        )}
      </Drawer>
    </Card>
  )
}
