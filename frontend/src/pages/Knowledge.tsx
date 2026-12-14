import { Alert, Button, Card, Form, Input, InputNumber, List, Space, Tag, Typography } from 'antd'
import { App as AntdApp } from 'antd'
import { useState } from 'react'
import { ingestDocument, searchKnowledge } from '../api/knowledge'
import type { ChunkSearchResult } from '../api/types'
import { KNOWLEDGE_NOT_READY_MSG } from '../utils/labels'

/**
 * 知识库页（路由 `/knowledge`，开发指南 6.1/9.2）：
 * 文档抓取入库 + 混合检索测试（后端已上线，见第 9 章）。
 */
export default function Knowledge() {
  const { message } = AntdApp.useApp()
  const [ingesting, setIngesting] = useState(false)
  const [searching, setSearching] = useState(false)
  const [chunks, setChunks] = useState<ChunkSearchResult[]>([])

  /** 404 时转换为友好提示（后端未上线） */
  const friendlyError = (error: unknown, fallback: string): string => {
    const msg = error instanceof Error ? error.message : fallback
    return msg === 'Not Found' ? KNOWLEDGE_NOT_READY_MSG : msg
  }

  const onIngest = async (values: { url: string }) => {
    setIngesting(true)
    try {
      const result = await ingestDocument(values.url)
      message.success(`入库成功，共 ${result.chunks_count} 个切片`)
    } catch (error) {
      message.error(friendlyError(error, '抓取失败'))
    } finally {
      setIngesting(false)
    }
  }

  const onSearch = async (values: { q: string; top_k: number }) => {
    setSearching(true)
    try {
      setChunks(await searchKnowledge(values.q, values.top_k))
      if (chunks.length === 0) message.info('未检索到相关片段')
    } catch (error) {
      message.error(friendlyError(error, '检索失败'))
    } finally {
      setSearching(false)
    }
  }

  return (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <Alert
        type="success"
        showIcon
        message="RAG 知识库已上线"
        description="支持抓取公开政策文档入库（切片 + BGE 嵌入 + ChromaDB）与 BM25+向量混合检索；检索评估报告见 docs/05-testing/rag-evaluation-report.md。"
      />

      <Card title="抓取政策文档入库" size="small">
        <Form layout="inline" onFinish={onIngest} disabled={ingesting}>
          <Form.Item
            name="url"
            label="文档 URL"
            rules={[
              { required: true, message: '请输入文档链接' },
              { type: 'url', message: '请输入合法的 URL' },
            ]}
          >
            <Input placeholder="https://example.com/policy" style={{ width: 360 }} />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={ingesting}>
              抓取并入库
            </Button>
          </Form.Item>
        </Form>
      </Card>

      <Card title="检索测试" size="small">
        <Form layout="inline" onFinish={onSearch} disabled={searching}>
          <Form.Item
            name="q"
            label="查询词"
            rules={[{ required: true, message: '请输入查询词' }]}
          >
            <Input placeholder="如：抖音 违规词 规则" style={{ width: 280 }} />
          </Form.Item>
          <Form.Item name="top_k" label="Top K" initialValue={5}>
            <InputNumber min={1} max={20} style={{ width: 80 }} />
          </Form.Item>
          <Form.Item>
            <Button htmlType="submit" loading={searching}>
              检索
            </Button>
          </Form.Item>
        </Form>

        {chunks.length > 0 && (
          <List
            style={{ marginTop: 16 }}
            bordered
            dataSource={chunks}
            renderItem={(chunk) => (
              <List.Item>
                <List.Item.Meta
                  title={
                    <Space size="small">
                      <Typography.Text strong>{chunk.title}</Typography.Text>
                      <Tag color="blue">{chunk.platform}</Tag>
                      <Tag color="green">score {chunk.score.toFixed(3)}</Tag>
                    </Space>
                  }
                  description={
                    <Typography.Paragraph ellipsis={{ rows: 2 }} style={{ marginBottom: 0 }}>
                      {chunk.content}
                    </Typography.Paragraph>
                  }
                />
              </List.Item>
            )}
          />
        )}
      </Card>
    </Space>
  )
}
