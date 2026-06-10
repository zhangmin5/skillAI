import { useState } from 'react'
import {
  Modal,
  Form,
  Input,
  Switch,
  Button,
  Space,
  Alert,
  Card,
  Statistic,
  Row,
  Col,
  Typography,
  Divider,
  Tag,
  message,
} from 'antd'
import {
  PlayCircleOutlined,
  ThunderboltOutlined,
  DollarOutlined,
  FieldTimeOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  LoadingOutlined,
  LinkOutlined,
} from '@ant-design/icons'
import { skillApi } from '../../api/client'
import type { Skill } from '../../api/types'
import { useNavigate } from 'react-router-dom'

const { Text, Paragraph } = Typography

interface InvokeResult {
  execution_id?: string
  status?: string
  output?: Record<string, any>
  error?: string | null | undefined
  tokens_used?: number
  cost?: number
  duration_ms?: number
  mode?: string
}

interface SkillInvokeModalProps {
  skill: Skill
  open: boolean
  onClose: () => void
}

export default function SkillInvokeModal({ skill, open, onClose }: SkillInvokeModalProps) {
  const [form] = Form.useForm()
  const navigate = useNavigate()
  const [invoking, setInvoking] = useState(false)
  const [asyncMode, setAsyncMode] = useState(false)
  const [result, setResult] = useState<InvokeResult | null>(null)

  const handleInvoke = async () => {
    try {
      const values = await form.validateFields()
      setInvoking(true)
      setResult(null)

      const inputJson = values.input_text
        ? JSON.parse(values.input_text)
        : {}

      const res = await skillApi.invoke(skill.id, {
        input: inputJson,
        version: values.version || undefined,
        async_mode: asyncMode,
      })

      setResult(res.data.data)
      if (asyncMode) {
        message.success('异步任务已提交')
      }
    } catch (err: any) {
      if (err.response?.data?.detail) {
        message.error(err.response.data.detail)
      } else if (err instanceof SyntaxError) {
        message.error('输入 JSON 格式错误，请检查')
      } else if (err.errorFields) {
        // form validation error — ignore, antd shows inline
      } else {
        message.error('调用失败: ' + err.message)
      }
    } finally {
      setInvoking(false)
    }
  }

  const handleClose = () => {
    setResult(null)
    form.resetFields()
    setAsyncMode(false)
    onClose()
  }

  const handleViewDetail = () => {
    if (result?.execution_id) {
      handleClose()
      navigate(`/executions/${result.execution_id}`)
    }
  }

  const STATUS_ICON: Record<string, React.ReactNode> = {
    success: <CheckCircleOutlined style={{ color: '#52c41a' }} />,
    failed: <CloseCircleOutlined style={{ color: '#ff4d4f' }} />,
    queued: <LoadingOutlined style={{ color: '#1677ff' }} />,
  }

  return (
    <Modal
      title={`调用技能: ${skill.name}`}
      open={open}
      onCancel={handleClose}
      width={640}
      footer={[
        <Button key="cancel" onClick={handleClose}>
          关闭
        </Button>,
        <Button
          key="invoke"
          type="primary"
          icon={<PlayCircleOutlined />}
          loading={invoking}
          onClick={handleInvoke}
        >
          {asyncMode ? '异步调用' : '执行'}
        </Button>,
      ]}
    >
      <Form form={form} layout="vertical">
        <Form.Item name="version" label="版本号（留空使用最新版本）">
          <Input type="number" placeholder={`当前版本: v${skill.current_version}`} />
        </Form.Item>

        <Form.Item name="input_text" label="输入参数 (JSON)">
          <Input.TextArea
            rows={6}
            placeholder={'{\n  "key": "value"\n}'}
            style={{ fontFamily: 'monospace' }}
          />
        </Form.Item>

        <Form.Item label="异步执行">
          <Space>
            <Switch checked={asyncMode} onChange={setAsyncMode} />
            <Text type="secondary">
              {asyncMode ? '任务将提交到队列异步执行' : '同步执行，等待结果返回'}
            </Text>
          </Space>
        </Form.Item>
      </Form>

      {/* Result Section */}
      {result && (
        <>
          <Divider />
          <div style={{ marginBottom: 16 }}>
            <Space>
              <Tag
                color={result.status === 'success' ? 'success' : result.status === 'failed' ? 'error' : 'processing'}
                icon={STATUS_ICON[result.status || 'queued']}
              >
                {result.status === 'success' ? '执行成功' : result.status === 'failed' ? '执行失败' : '已排队'}
              </Tag>
              {result.execution_id && (
                <Button type="link" icon={<LinkOutlined />} size="small" onClick={handleViewDetail}>
                  查看详情
                </Button>
              )}
            </Space>
          </div>

          {/* Metrics (sync mode) */}
          {result.mode === 'sync' && (
            <Row gutter={12} style={{ marginBottom: 16 }}>
              <Col span={8}>
                <Card size="small">
                  <Statistic
                    title="耗时"
                    value={(result.duration_ms || 0) / 1000}
                    precision={2}
                    suffix="秒"
                    prefix={<FieldTimeOutlined />}
                    valueStyle={{ fontSize: 16 }}
                  />
                </Card>
              </Col>
              <Col span={8}>
                <Card size="small">
                  <Statistic
                    title="Token"
                    value={result.tokens_used || 0}
                    prefix={<ThunderboltOutlined />}
                    valueStyle={{ fontSize: 16 }}
                  />
                </Card>
              </Col>
              <Col span={8}>
                <Card size="small">
                  <Statistic
                    title="成本"
                    value={result.cost || 0}
                    precision={6}
                    prefix={<DollarOutlined />}
                    suffix="USD"
                    valueStyle={{ fontSize: 16 }}
                  />
                </Card>
              </Col>
            </Row>
          )}

          {/* Output (sync mode) */}
          {result.mode === 'sync' && result.output && (
            <Card title="输出结果" size="small">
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
                  {JSON.stringify(result.output, null, 2)}
                </pre>
              </Paragraph>
            </Card>
          )}

          {/* Error */}
          {result.error && (
            <Alert type="error" message={result.error} style={{ marginTop: 8 }} />
          )}

          {/* Async mode info */}
          {result.mode === 'async' && (
            <Alert
              type="info"
              message="任务已提交到队列"
              description={
                <span>
                  执行 ID: <Text code copyable>{result.execution_id}</Text>
                </span>
              }
            />
          )}
        </>
      )}
    </Modal>
  )
}
