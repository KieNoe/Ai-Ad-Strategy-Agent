import { App as AntdApp, Card, Col, Empty, Row } from 'antd'
import { useNavigate } from 'react-router-dom'
import ConfigForm, { type ConfigFormValues } from '../components/ConfigForm'
import StreamLog from '../components/StreamLog'
import StrategyResult from '../components/StrategyResult'
import { executeStrategy, generateStrategy } from '../api/strategy'
import type { GenerateResultEvent } from '../api/types'
import { useAuthStore } from '../store/useAuthStore'
import { useStrategyStore } from '../store/useStrategyStore'
import { consumeSse } from '../utils/sse'

/**
 * 策略生成页（路由 `/`，开发指南 6.1/6.2/6.3）：
 * 左栏配置表单，右上流式日志，右下策略结果 + 确认执行。
 */
export default function StrategyGenerate() {
  const { message } = AntdApp.useApp()
  const navigate = useNavigate()
  const token = useAuthStore((state) => state.token)
  const logout = useAuthStore((state) => state.logout)

  const {
    currentStrategy,
    logs,
    loading,
    executing,
    execution,
    setCurrentStrategy,
    appendLog,
    clearLogs,
    setLoading,
    setExecuting,
    setExecution,
  } = useStrategyStore()

  /** 提交表单：SSE 流式生成，实时追加日志，捕获 result 事件 */
  const handleSubmit = async (values: ConfigFormValues) => {
    setLoading(true)
    clearLogs()
    setCurrentStrategy(null)
    setExecution(null)
    try {
      const response = await generateStrategy(values, token)
      if (response.status === 401) {
        logout()
        navigate('/login', { replace: true })
        return
      }
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as {
          msg?: string;
        } | null
        throw new Error(body?.msg ?? `请求失败（HTTP ${response.status}）`)
      }
      await consumeSse(response, (entry) => {
        appendLog(entry)
        if (entry.event === 'result') {
          const data = JSON.parse(entry.data) as GenerateResultEvent
          setCurrentStrategy({ id: data.strategy_id, json: data.strategy })
        }
        if (entry.event === 'error') {
          const data = JSON.parse(entry.data) as { msg?: string }
          throw new Error(data.msg ?? '策略生成失败')
        }
      })
      message.success('策略生成完成，请确认后执行')
    } catch (error) {
      message.error(error instanceof Error ? error.message : '策略生成失败')
    } finally {
      setLoading(false)
    }
  }

  /** 确认执行：调用模拟广告平台 */
  const handleExecute = async () => {
    if (!currentStrategy) return
    setExecuting(true)
    try {
      const result = await executeStrategy(currentStrategy.id)
      setExecution(result)
      message.success('已提交模拟广告平台执行')
    } catch (error) {
      message.error(error instanceof Error ? error.message : '执行失败')
    } finally {
      setExecuting(false)
    }
  }

  return (
    <Row gutter={16} align="top">
      <Col xs={24} lg={9}>
        <Card title="投放配置">
          <ConfigForm loading={loading} onSubmit={handleSubmit} />
        </Card>
      </Col>
      <Col xs={24} lg={15}>
        <Card title="Agent 执行日志" style={{ marginBottom: 16 }}>
          {logs.length === 0 && !loading ? (
            <Empty description="提交配置后，这里将实时展示 Agent 的思考过程" />
          ) : (
            <StreamLog logs={logs} />
          )}
        </Card>
        <Card title="策略结果">
          <StrategyResult
            strategy={currentStrategy?.json ?? null}
            execution={execution}
            executing={executing}
            onExecute={handleExecute}
          />
        </Card>
      </Col>
    </Row>
  )
}
