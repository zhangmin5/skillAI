import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  Card,
  Descriptions,
  Tag,
  Timeline,
  Spin,
  Button,
  Space,
  Statistic,
  Row,
  Col,
  Typography,
  message,
  Alert,
} from 'antd'
import {
  ArrowLeftOutlined,
  ReloadOutlined,
  StopOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  LoadingOutlined,
  ExclamationCircleOutlined,
  ThunderboltOutlined,
  DollarOutlined,
  FieldTimeOutlined,
} from '@ant-design/icons'
import { executionApi } from '../../api/client'

const { Title, Text } = Typography
const { Paragraph } = Typography

const STATUS_CONFIG: Record<string, { color: string; icon: React.ReactNode; label: string }> = {
  running: { color: 'processing', icon: <LoadingOutlined />, label: '运行中' },
  success: { color: 'success', icon: <CheckCircleOutlined />, label: '成功' },
  failed: { color: 'error', icon: <CloseCircleOutlined />, label: '失败' },
  cancelled: { color: 'warning', icon: <ExclamationCircleOutlined />, label: '已取消' },
}

const LOG_LEVEL_COLORS: Record<string, string> = {
  debug: 'default',
  info: 'blue',
  warn: 'orange',
  error: 'red',
}

interface ExecutionLog {
  id: string
  execution_id: string
  node_id: string | null
  level: string
  message: string
  data: Record<string, any> | null
  timestamp: string
}

interface ExecutionData {
  id: string
  tenant_id: string
  target_type: string
  target_id: string
  trigger_type: string
  status: string
  input_data: Record<string, any>
  output_data: Record<string, any> | null
  error: string | null | undefined
  tokens_used: number
  cost: number
  duration_ms: number
  retry_count: number
  config_snapshot: Record<string, any> | null
  started_at: string
  finished_at: string | null
  created_by: string | null
  logs: ExecutionLog[]
}

export default function ExecutionDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [execution, setExecution] = useState<ExecutionData | null>(null)

  const fetchExecution = async () => {
    if (!id) return
    setLoading(true)
    try {
      const res = await executionApi.get(id)
      setExecution(res.data.data)
    } catch (err: any) {
      message.error('加载执行详情失败: ' + (err.response?.data?.detail || err.message))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchExecution()
  }, [id])

  // Auto-refresh for running executions
  useEffect(() => {
    if (execution?.status !== 'running') return
    const timer = setInterval(fetchExecution, 3000)
    return () => clearInterval(timer)
  }, [execution?.status])

  const handleCancel = async () => {
    if (!id) return
    setActionLoading(true)
    try {
      await executionApi.cancel(id)
      message.success('执行已取消')
      fetchExecution()
    } catch (err: any) {
      message.error('取消失败: ' + (err.response?.data?.detail || err.message))
    } finally {
      setActionLoading(false)
    }
  }

  const handleRetry = async () => {
    if (!id) return
    setActionLoading(true)
    try {
      const res = await executionApi.retry(id)
      const newId = res.data.data?.execution_id
      message.success('已重新执行')
      if (newId) {
        navigate(`/executions/${newId}`)
      } else {
        fetchExecution()
      }
    } catch (err: any) {
      message.error('重试失败: ' + (err.response?.data?.detail || err.message))
    } finally {
      setActionLoading(false)
    }
  }

  if (loading && !execution) {
    return (
      <div style={{ textAlign: 'center', padding: 100 }}>
        <Spin size="large" />
      </div>
    )
  }

  if (!execution) {
    return <Alert type="error" message="执行记录不存在" />
  }

  const statusCfg = STATUS_CONFIG[execution.status] || STATUS_CONFIG.running
  const durationSec = (execution.duration_ms / 1000).toFixed(2)
  const costFormatted = `$${execution.cost.toFixed(6)}`
  const targetTypeLabel: Record<string, string> = { skill: '技能', workflow: '工作流', agent: 'Agent' }

  return (
    <div>
      {/* Header */}
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Space>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate(-1)}>
            返回
          </Button>
          <Title level={4} style={{ margin: 0 }}>
            执行详情
          </Title>
          <Tag color={statusCfg.color} icon={statusCfg.icon}>
            {statusCfg.label}
          </Tag>
        </Space>
        <Space>
          {execution.status === 'running' && (
            <Button
              danger
              icon={<StopOutlined />}
              onClick={handleCancel}
              loading={actionLoading}
            >
              取消执行
            </Button>
          )}
          {(execution.status === 'failed' || execution.status === 'cancelled') && (
            <Button
              type="primary"
              icon={<ReloadOutlined />}
              onClick={handleRetry}
              loading={actionLoading}
            >
              重新执行
            </Button>
          )}
        </Space>
      </div>

      {/* Metrics Cards */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card>
            <Statistic
              title="耗时"
              value={durationSec}
              suffix="秒"
              prefix={<FieldTimeOutlined />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="Token 用量"
              value={execution.tokens_used}
              prefix={<ThunderboltOutlined />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="成本"
              value={costFormatted}
              prefix={<DollarOutlined />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="重试次数"
              value={execution.retry_count}
              prefix={<ReloadOutlined />}
            />
          </Card>
        </Col>
      </Row>

      {/* Details */}
      <Row gutter={16}>
        <Col span={12}>
          <Card title="基本信息" size="small" style={{ marginBottom: 16 }}>
            <Descriptions column={1} size="small">
              <Descriptions.Item label="执行 ID">
                <Text copyable code style={{ fontSize: 12 }}>{execution.id}</Text>
              </Descriptions.Item>
              <Descriptions.Item label="类型">
                {targetTypeLabel[execution.target_type] || execution.target_type}
              </Descriptions.Item>
              <Descriptions.Item label="触发方式">{execution.trigger_type}</Descriptions.Item>
              <Descriptions.Item label="开始时间">
                {new Date(execution.started_at).toLocaleString('zh-CN')}
              </Descriptions.Item>
              <Descriptions.Item label="结束时间">
                {execution.finished_at ? new Date(execution.finished_at).toLocaleString('zh-CN') : '-'}
              </Descriptions.Item>
            </Descriptions>
          </Card>

          {/* Input */}
          <Card title="输入数据" size="small" style={{ marginBottom: 16 }}>
            <Paragraph>
              <pre style={{
                background: '#f6f8fa',
                padding: 12,
                borderRadius: 6,
                fontSize: 12,
                maxHeight: 300,
                overflow: 'auto',
                margin: 0,
              }}>
                {JSON.stringify(execution.input_data, null, 2)}
              </pre>
            </Paragraph>
          </Card>

          {/* Output */}
          <Card
            title={execution.status === 'failed' ? '错误信息' : '输出数据'}
            size="small"
            style={{ marginBottom: 16 }}
          >
            {execution.error ? (
              <Alert type="error" message={execution.error} style={{ marginBottom: 8 }} />
            ) : null}
            {execution.output_data ? (
              <Paragraph>
                <pre style={{
                  background: '#f6f8fa',
                  padding: 12,
                  borderRadius: 6,
                  fontSize: 12,
                  maxHeight: 300,
                  overflow: 'auto',
                  margin: 0,
                }}>
                  {JSON.stringify(execution.output_data, null, 2)}
                </pre>
              </Paragraph>
            ) : !execution.error ? (
              <Text type="secondary">暂无输出数据</Text>
            ) : null}
          </Card>
        </Col>

        <Col span={12}>
          {/* Execution Logs Timeline */}
          <Card title="执行日志" size="small">
            {execution.logs && execution.logs.length > 0 ? (
              <Timeline
                items={execution.logs.map((log) => ({
                  color: LOG_LEVEL_COLORS[log.level] || 'blue',
                  children: (
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <Tag
                          color={LOG_LEVEL_COLORS[log.level]}
                          style={{ fontSize: 11, marginRight: 8 }}
                        >
                          {log.level.toUpperCase()}
                        </Tag>
                        <Text type="secondary" style={{ fontSize: 11 }}>
                          {new Date(log.timestamp).toLocaleTimeString('zh-CN')}
                        </Text>
                      </div>
                      <div style={{ marginTop: 4 }}>{log.message}</div>
                      {log.node_id && (
                        <Text type="secondary" style={{ fontSize: 11 }}>
                          Node: {log.node_id}
                        </Text>
                      )}
                    </div>
                  ),
                }))}
              />
            ) : (
              <Text type="secondary">暂无日志</Text>
            )}
          </Card>
        </Col>
      </Row>
    </div>
  )
}
