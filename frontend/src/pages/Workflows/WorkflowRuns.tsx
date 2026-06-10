import { useEffect, useState } from 'react'
import {
  Table, Tag, Typography, Card, Descriptions, Timeline, Modal, Button, Space,
  Spin, Empty, Progress,
} from 'antd'
import {
  CheckCircleOutlined, CloseCircleOutlined, ClockCircleOutlined,
  LoadingOutlined, EyeOutlined,
} from '@ant-design/icons'
import { useParams, useNavigate } from 'react-router-dom'
import { executionApi } from '../../api/client'

const { Title, Text } = Typography

interface NodeStatus {
  node_id: string
  level: string
  message: string
  timestamp: string
  data?: any
}

interface Run {
  id: string
  status: string
  trigger_type: string
  input: any
  output: any
  error: string | null
  tokens_used: number
  cost: number
  started_at: string | null
  finished_at: string | null
  duration_seconds: number | null
  node_status: NodeStatus[]
}

interface RunDetail extends Run {
  workflow_id: string
  nodes: Record<string, { logs: any[]; status: string; output: any }>
  node_outputs: any
}

const statusConfig: Record<string, { color: string; icon: React.ReactNode; label: string }> = {
  running: { color: 'processing', icon: <LoadingOutlined />, label: '运行中' },
  success: { color: 'success', icon: <CheckCircleOutlined />, label: '成功' },
  failed: { color: 'error', icon: <CloseCircleOutlined />, label: '失败' },
  cancelled: { color: 'warning', icon: <ClockCircleOutlined />, label: '已取消' },
}

export default function WorkflowRuns() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [runs, setRuns] = useState<Run[]>([])
  const [loading, setLoading] = useState(true)
  const [detailOpen, setDetailOpen] = useState(false)
  const [detail, setDetail] = useState<RunDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  useEffect(() => {
    if (!id) return
    // Fetch executions for this workflow from the executions endpoint
    // NOTE: Backend does not have a dedicated /workflows/:id/runs endpoint.
    // We use /executions?target_type=workflow&target_id=id instead.
    const fetchRuns = async () => {
      try {
        const res = await executionApi.list({ target_type: 'workflow', target_id: id, page: 1, page_size: 50 })
        const data = res.data.data
        if (data.items && data.items.length > 0) {
          const mapped: Run[] = data.items.map((exec) => ({
            id: exec.id,
            status: exec.status,
            trigger_type: exec.trigger_type,
            input: exec.input_data,
            output: exec.output_data,
            error: exec.error ?? null,
            tokens_used: exec.tokens_used,
            cost: exec.cost,
            started_at: exec.started_at,
            finished_at: exec.finished_at,
            duration_seconds: exec.duration_ms ? exec.duration_ms / 1000 : null,
            node_status: [], // Not available from list endpoint
          }))
          setRuns(mapped)
        } else {
          // No real data — fall back to empty state
          setRuns([])
        }
      } catch {
        // API error — show empty state
        setRuns([])
      } finally {
        setLoading(false)
      }
    }
    fetchRuns()
  }, [id])

  const viewDetail = async (runId: string) => {
    setDetailLoading(true)
    setDetailOpen(true)
    // In production: fetch from /workflows/{id}/runs/{runId}/detail
    const run = runs.find((r) => r.id === runId)
    if (run) {
      const nodes: Record<string, any> = {}
      for (const ns of run.node_status) {
        if (!nodes[ns.node_id]) nodes[ns.node_id] = { logs: [], status: 'unknown' }
        nodes[ns.node_id].logs.push({ level: ns.level, message: ns.message })
        if (ns.level === 'error') nodes[ns.node_id].status = 'failed'
        else if (ns.level === 'info' && ns.message.includes('完成')) nodes[ns.node_id].status = 'success'
        else nodes[ns.node_id].status = 'running'
      }
      setDetail({ ...run, workflow_id: id || '', nodes, node_outputs: run.output || {} })
    }
    setDetailLoading(false)
  }

  const nodeTypeIcons: Record<string, string> = {
    input: '📥', output: '📤', llm: '🤖', tool: '🔧',
    condition: '🔀', transform: '⚡', code: '💻',
  }

  const columns = [
    { title: '运行 ID', dataIndex: 'id', key: 'id', render: (id: string) => id.slice(0, 8) },
    { title: '状态', dataIndex: 'status', key: 'status', render: (s: string) => {
      const cfg = statusConfig[s] || { color: 'default', icon: null, label: s }
      return <Tag icon={cfg.icon} color={cfg.color}>{cfg.label}</Tag>
    }},
    { title: '触发', dataIndex: 'trigger_type', key: 'trigger' },
    { title: 'Token', dataIndex: 'tokens_used', key: 'tokens', render: (v: number) => v?.toLocaleString() },
    { title: '费用', dataIndex: 'cost', key: 'cost', render: (v: number) => `$${(v ?? 0).toFixed(4)}` },
    { title: '耗时', dataIndex: 'duration_seconds', key: 'duration',
      render: (v: number | null) => v != null ? `${v.toFixed(1)}s` : '-' },
    { title: '节点进度', key: 'nodes', render: (_: any, r: Run) => {
      const completed = r.node_status.filter((n) => n.message?.includes('完成')).length
      const total = Math.max(r.node_status.length, 1)
      return <Progress percent={Math.round((completed / total) * 100)} size="small" status={r.status === 'failed' ? 'exception' : undefined} />
    }},
    { title: '开始时间', dataIndex: 'started_at', key: 'start',
      render: (t: string) => t ? new Date(t).toLocaleString('zh-CN') : '-' },
    {
      title: '操作', key: 'actions',
      render: (_: any, r: Run) => (
        <Button size="small" icon={<EyeOutlined />} onClick={() => viewDetail(r.id)}>详情</Button>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Space>
          <Button onClick={() => navigate('/workflows')}>← 返回</Button>
          <Title level={4} style={{ margin: 0 }}>运行历史</Title>
        </Space>
      </div>

      <Table rowKey="id" columns={columns} dataSource={runs} loading={loading} size="small" />

      <Modal
        title="运行详情"
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={700}
      >
        {detailLoading ? <Spin /> : detail ? (
          <div>
            <Descriptions column={3} size="small" style={{ marginBottom: 16 }}>
              <Descriptions.Item label="状态">
                <Tag {...statusConfig[detail.status]}>{statusConfig[detail.status]?.label}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="耗时">
                {detail.duration_seconds?.toFixed(1)}s
              </Descriptions.Item>
              <Descriptions.Item label="Token">
                {detail.tokens_used?.toLocaleString()}
              </Descriptions.Item>
            </Descriptions>

            {detail.error && (
              <Card size="small" style={{ marginBottom: 16, borderColor: '#ff4d4f' }}>
                <Text type="danger">❌ {detail.error}</Text>
              </Card>
            )}

            <Title level={5}>节点执行时间线</Title>
            <Timeline
              items={Object.entries(detail.nodes).map(([nodeId, node]: [string, any]) => ({
                color: node.status === 'success' ? 'green' : node.status === 'failed' ? 'red' : 'blue',
                children: (
                  <div>
                    <div style={{ fontWeight: 500, marginBottom: 4 }}>
                      {nodeTypeIcons[nodeId] || '📦'} {nodeId}
                      <Tag color={node.status === 'success' ? 'success' : node.status === 'failed' ? 'error' : 'processing'}
                        style={{ marginLeft: 8 }}>
                        {node.status === 'success' ? '完成' : node.status === 'failed' ? '失败' : '运行中'}
                      </Tag>
                    </div>
                    {node.logs.map((log: any, i: number) => (
                      <div key={i} style={{ fontSize: 12, color: '#666' }}>
                        {log.level === 'error' ? '❌' : '✓'} {log.message}
                      </div>
                    ))}
                  </div>
                ),
              }))}
            />

            {detail.output && (
              <>
                <Title level={5}>输出结果</Title>
                <Card size="small">
                  <pre style={{ fontSize: 12, maxHeight: 200, overflow: 'auto', margin: 0 }}>
                    {JSON.stringify(detail.output, null, 2)}
                  </pre>
                </Card>
              </>
            )}
          </div>
        ) : <Empty />}
      </Modal>
    </div>
  )
}
