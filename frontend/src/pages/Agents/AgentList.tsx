import { useEffect, useState } from 'react'
import { Table, Button, Space, Tag, Modal, Form, Input, Select, Typography, message } from 'antd'
import { PlusOutlined, MessageOutlined, DeleteOutlined } from '@ant-design/icons'
import { agentApi } from '../../api/client'
import type { Agent } from '../../api/types'
import AgentChat from './AgentChat'

const { Title } = Typography
const { TextArea } = Input

export default function AgentList() {
  const [agents, setAgents] = useState<Agent[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [createOpen, setCreateOpen] = useState(false)
  const [chatAgent, setChatAgent] = useState<Agent | null>(null)
  const [form] = Form.useForm()

  const fetchData = async (p = page) => {
    try {
      const res = await agentApi.list({ page: p, page_size: 20 })
      const d = res.data.data
      setAgents(d.items || [])
      setTotal(d.total || 0)
    } catch { /* handled */ }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchData() }, [page])

  const handleCreate = async (values: Record<string, any>) => {
    await agentApi.create(values)
    message.success('Agent 创建成功')
    setCreateOpen(false)
    form.resetFields()
    fetchData()
  }

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name',
      render: (name: string, record: Agent) => (
        <Button type="link" onClick={() => setChatAgent(record)}>{name}</Button>
      )},
    { title: '描述', dataIndex: 'description', key: 'description', ellipsis: true },
    {
      title: '模型', key: 'model',
      render: (_: any, r: Agent) => r.model_config ? `${r.model_config.provider}/${r.model_config.model}` : '-',
    },
    { title: '状态', dataIndex: 'status', key: 'status',
      render: (s: string) => <Tag color={s === 'published' ? 'success' : 'default'}>{s}</Tag> },
    {
      title: '操作', key: 'actions', width: 220,
      render: (_: any, record: Agent) => (
        <Space>
          <Button size="small" type="primary" icon={<MessageOutlined />} onClick={() => setChatAgent(record)}>
            对话
          </Button>
          <Button size="small" danger icon={<DeleteOutlined />}
            onClick={async () => { await agentApi.delete(record.id); message.success('已删除'); fetchData() }}>
            删除
          </Button>
        </Space>
      ),
    },
  ]

  // If a chat agent is selected, show the chat interface
  if (chatAgent) {
    return (
      <div>
        <Button onClick={() => setChatAgent(null)} style={{ marginBottom: 12 }}>← 返回 Agent 列表</Button>
        <AgentChat
          agentId={chatAgent.id}
          agentName={chatAgent.name}
          onClose={() => setChatAgent(null)}
        />
      </div>
    )
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Title level={4} style={{ margin: 0 }}>Agent 管理</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>创建 Agent</Button>
      </div>

      <Table rowKey="id" columns={columns} dataSource={agents} loading={loading}
        pagination={{ current: page, total, pageSize: 20, onChange: setPage }} />

      <Modal title="创建 Agent" open={createOpen} onCancel={() => setCreateOpen(false)} onOk={() => form.submit()} width={600}>
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input placeholder="例如：客服助手" />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input placeholder="Agent 的功能描述" />
          </Form.Item>
          <Form.Item name="system_prompt" label="系统提示词">
            <TextArea rows={4} placeholder="你是一个..." />
          </Form.Item>
          <Form.Item name={['model_config', 'provider']} label="模型提供商" initialValue="openai">
            <Select options={[
              { value: 'openai', label: 'OpenAI' },
              { value: 'anthropic', label: 'Anthropic' },
              { value: 'tongyi', label: '通义千问' },
              { value: 'deepseek', label: 'DeepSeek' },
              { value: 'gemini', label: 'Google Gemini' },
              { value: 'zhipu', label: '智谱 GLM' },
              { value: 'wenxin', label: '文心一言' },
              { value: 'minimax', label: 'MiniMax' },
            ]} />
          </Form.Item>
          <Form.Item name={['model_config', 'model']} label="模型" initialValue="gpt-4o">
            <Input placeholder="gpt-4o" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
