import { useEffect, useState } from 'react'
import { Table, Button, Space, Tag, Modal, Form, Input, Select, Typography, message, Card } from 'antd'
import { PlusOutlined, CheckCircleOutlined, CloseCircleOutlined } from '@ant-design/icons'
import { modelApi } from '../../api/client'
import type { ModelProvider, ModelInfo } from '../../api/types'

const { Title } = Typography

export default function ModelList() {
  const [providers, setProviders] = useState<ModelProvider[]>([])
  const [models, setModels] = useState<ModelInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [addOpen, setAddOpen] = useState(false)
  const [form] = Form.useForm()

  const fetchData = async () => {
    try {
      const [provRes, modelRes] = await Promise.all([
        modelApi.listProviders(),
        modelApi.listModels(),
      ])
      setProviders(provRes.data.data || [])
      setModels((modelRes.data.data?.models || []) as ModelInfo[])
    } catch { /* handled */ }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchData() }, [])

  const handleAddProvider = async (values: Record<string, unknown>) => {
    await modelApi.createProvider(values)
    message.success('模型提供商已添加')
    setAddOpen(false)
    form.resetFields()
    fetchData()
  }

  const handleValidate = async (id: string) => {
    try {
      const res = await modelApi.validateProvider(id)
      const valid = res.data.data?.valid
      message.success(valid ? '验证通过 ✓' : '验证失败')
      fetchData()
    } catch {
      message.error('验证失败')
    }
  }

  const providerColumns = [
    { title: '名称', dataIndex: 'name', key: 'name' },
    { title: '类型', dataIndex: 'provider_type', key: 'type',
      render: (t: string) => <Tag color="blue">{t}</Tag> },
    { title: '状态', dataIndex: 'status', key: 'status',
      render: (s: string) => <Tag color={s === 'active' ? 'success' : 'error'} icon={s === 'active' ? <CheckCircleOutlined /> : <CloseCircleOutlined />}>{s}</Tag> },
    { title: '优先级', dataIndex: 'priority', key: 'priority' },
    {
      title: '操作', key: 'actions',
      render: (_: unknown, record: ModelProvider) => (
        <Button size="small" onClick={() => handleValidate(record.id)}>验证</Button>
      ),
    },
  ]

  const modelColumns = [
    { title: '模型', dataIndex: 'display_name', key: 'name' },
    { title: '模型 ID', dataIndex: 'model_id', key: 'model_id' },
    { title: '提供商', dataIndex: 'provider_type', key: 'provider',
      render: (t: string) => <Tag>{t}</Tag> },
    { title: '最大 Token', dataIndex: 'max_tokens', key: 'max_tokens' },
    { title: '上下文窗口', dataIndex: 'context_window', key: 'context_window' },
    {
      title: '能力', dataIndex: 'capabilities', key: 'capabilities',
      render: (caps: Record<string, boolean>) => (
        <Space size={[4, 4]} wrap>
          {Object.entries(caps).filter(([, v]) => v).map(([k]) => (
            <Tag key={k} color="processing">{k}</Tag>
          ))}
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Title level={4} style={{ margin: 0 }}>模型管理</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setAddOpen(true)}>
          添加提供商
        </Button>
      </div>

      <Card title="模型提供商" style={{ marginBottom: 24 }}>
        <Table rowKey="id" columns={providerColumns} dataSource={providers} loading={loading} pagination={false} size="small" />
      </Card>

      <Card title="可用模型">
        <Table rowKey="id" columns={modelColumns} dataSource={models} loading={loading} pagination={false} size="small" />
      </Card>

      <Modal title="添加模型提供商" open={addOpen} onCancel={() => setAddOpen(false)} onOk={() => form.submit()} width={500}>
        <Form form={form} layout="vertical" onFinish={handleAddProvider}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input placeholder="例如：我的 OpenAI" />
          </Form.Item>
          <Form.Item name="provider_type" label="提供商类型" rules={[{ required: true }]}>
            <Select options={[
              { value: 'openai', label: 'OpenAI' },
              { value: 'anthropic', label: 'Anthropic (Claude)' },
              { value: 'gemini', label: 'Google Gemini' },
              { value: 'tongyi', label: '通义千问 (阿里)' },
              { value: 'wenxin', label: '文心一言 (百度)' },
              { value: 'zhipu', label: '智谱 GLM' },
              { value: 'deepseek', label: 'DeepSeek' },
              { value: 'minimax', label: 'MiniMax' },
            ]} />
          </Form.Item>
          <Form.Item name="api_key" label="API Key">
            <Input.Password placeholder="sk-..." />
          </Form.Item>
          <Form.Item name="base_url" label="自定义 Base URL（可选）">
            <Input placeholder="留空使用官方地址" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
