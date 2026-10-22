import { Button, Form, Input, InputNumber, Select } from 'antd'
import type { GenerateRequest, Goal, Platform } from '../api/types'

/** 表单字段值（与 GenerateRequest 一致） */
export type ConfigFormValues = GenerateRequest

interface ConfigFormProps {
  loading: boolean
  onSubmit: (values: ConfigFormValues) => void
}

/** 平台选项（后端枚举） */
const PLATFORM_OPTIONS: { value: Platform; label: string }[] = [
  { value: 'douyin', label: '抖音' },
  { value: 'wechat', label: '微信' },
  { value: 'weibo', label: '微博' },
  { value: 'xiaohongshu', label: '小红书' },
]

/** 营销目标选项（后端枚举） */
const GOAL_OPTIONS: { value: Goal; label: string }[] = [
  { value: 'awareness', label: '品牌认知' },
  { value: 'conversion', label: '转化' },
  { value: 'traffic', label: '流量' },
]

/**
 * 投放配置表单（开发指南 6.1/6.2）。
 * 校验规则与后端 JSON Schema（5.3）保持一致：预算 ≥100、周期 1-90 天。
 */
export default function ConfigForm({ loading, onSubmit }: ConfigFormProps) {
  const [form] = Form.useForm<ConfigFormValues>()

  return (
    <Form
      form={form}
      layout="vertical"
      initialValues={{
        platform: 'douyin',
        goal: 'conversion',
        duration_days: 10,
        budget: 10000,
      }}
      onFinish={onSubmit}
      disabled={loading}
    >
      <Form.Item
        name="platform"
        label="投放平台"
        rules={[{ required: true, message: '请选择投放平台' }]}
      >
        <Select options={PLATFORM_OPTIONS} />
      </Form.Item>

      <Form.Item
        name="budget"
        label="总预算（元）"
        rules={[
          { required: true, message: '请输入总预算' },
          { type: 'number', min: 100, message: '预算不得低于 100 元' },
        ]}
      >
        <InputNumber min={100} precision={2} style={{ width: '100%' }} />
      </Form.Item>

      <Form.Item
        name="duration_days"
        label="投放周期（天）"
        rules={[
          { required: true, message: '请输入投放周期' },
          { type: 'number', min: 1, max: 90, message: '周期需在 1-90 天之间' },
        ]}
      >
        <InputNumber min={1} max={90} precision={0} style={{ width: '100%' }} />
      </Form.Item>

      <Form.Item
        name="audience"
        label="目标受众"
        rules={[
          { required: true, message: '请描述目标受众' },
          { max: 255, message: '受众描述不超过 255 字' },
        ]}
      >
        <Input placeholder="如：18-30岁一线城市都市白领" maxLength={255} />
      </Form.Item>

      <Form.Item
        name="goal"
        label="营销目标"
        rules={[{ required: true, message: '请选择营销目标' }]}
      >
        <Select options={GOAL_OPTIONS} />
      </Form.Item>

      <Form.Item name="constraints" label="约束条件（选填）">
        <Input.TextArea
          rows={3}
          placeholder="如：仅工作日投放，避开凌晨时段"
          maxLength={500}
        />
      </Form.Item>

      <Form.Item>
        <Button type="primary" htmlType="submit" block loading={loading}>
          {loading ? 'Agent 生成中…' : '生成策略'}
        </Button>
      </Form.Item>
    </Form>
  )
}
