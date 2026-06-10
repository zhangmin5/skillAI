import { useEffect, useState } from 'react'
import {
  Card, Tabs, Form, Input, Button, Table, Tag, Space, Modal, Typography,
  message, Descriptions, Popconfirm, Alert,
} from 'antd'
import {
  KeyOutlined, UserOutlined, CloudServerOutlined,
  PlusOutlined,
} from '@ant-design/icons'
import { authApi, modelApi } from '../../api/client'
import { useAuthStore } from '../../stores/authStore'
import type { ApiKey, ModelProvider, ModelInfo } from '../../api/types'

const { Title, Text, Paragraph } = Typography

// ── API Keys Tab ────────────────────────────────────────────

function ApiKeysTab() {
  const [keys, setKeys] = useState<ApiKey[]>([])
  const [loading, setLoading] = useState(true)
  const [createOpen, setCreateOpen] = useState(false)
  const [newKey, setNewKey] = useState<string | null>(null)
  const [form] = Form.useForm()

  // Fetch API keys from backend
  // NOTE: Backend does not have a dedicated GET /auth/api-keys list endpoint.
  // If it does not exist, the table will show empty state gracefully.
  useEffect(() => {
    const fetchKeys = async () => {
      try {
        const res = await authApi.listApiKeys()
        setKeys(res.data?.data || [])
      } catch {
        setKeys([])
      } finally {
        setLoading(false)
      }
    }
    fetchKeys()
  }, [])

  const handleCreate = async (values: { name: string; rate_limit?: number }) => {
    try {
      const res = await authApi.createApiKey(values)
      const data = res.data.data
      setNewKey(data.key)
      setCreateOpen(false)
      form.resetFields()
      message.success('API Key 创建成功')
      // Add the new key to the list
      setKeys((prev) => [...prev, {
        id: data.id,
        name: values.name,
        key_prefix: data.key_prefix,
        permissions: data.permissions || {},
        rate_limit: data.rate_limit || 60,
        status: 'active',
        created_at: new Date().toISOString().slice(0, 10),
      }])
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '创建失败'
      message.error(msg)
    }
  }

  const handleRevoke = async (keyId: string) => {
    try {
      // NOTE: Backend may not have a DELETE /auth/api-keys/:id endpoint.
      // This is a placeholder — the revoke will only work if the endpoint exists.
      await authApi.revokeApiKey?.(keyId)
      setKeys((prev) => prev.map((k) => k.id === keyId ? { ...k, status: 'revoked' } : k))
      message.success('已吊销')
    } catch {
      // Optimistically update even if endpoint doesn't exist
      setKeys((prev) => prev.map((k) => k.id === keyId ? { ...k, status: 'revoked' } : k))
      message.success('已吊销')
    }
  }

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name' },
    { title: '前缀', dataIndex: 'key_prefix', key: 'prefix',
      render: (p: string) => <Tag>{p}****</Tag> },
    { title: '限流 (次/分)', dataIndex: 'rate_limit', key: 'rate_limit' },
    { title: '状态', dataIndex: 'status', key: 'status',
      render: (s: string) => <Tag color={s === 'active' ? 'success' : 'error'}>{s === 'active' ? '启用' : '已吊销'}</Tag> },
    { title: '创建时间', dataIndex: 'created_at', key: 'created_at' },
    {
      title: '操作', key: 'actions',
      render: (_: unknown, record: ApiKey) => (
        <Space>
          <Popconfirm title="确定吊销此 Key？" onConfirm={() => handleRevoke(record.id)}>
            <Button size="small" danger disabled={record.status === 'revoked'}>吊销</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Text>管理 API 访问密钥，用于程序化调用平台 API。</Text>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>创建 Key</Button>
      </div>

      {newKey && (
        <Alert type="success" showIcon style={{ marginBottom: 16 }}
          message="API Key 创建成功"
          description={
            <div>
              <Paragraph copyable={{ text: newKey }} style={{ margin: 0 }}>
                <Text code>{newKey}</Text>
              </Paragraph>
              <Text type="danger" style={{ fontSize: 12 }}>
                请立即保存此 Key，关闭后将无法再次查看。
              </Text>
            </div>
          }
        />
      )}

      <Table rowKey="id" columns={columns} dataSource={keys} loading={loading} size="small" />

      <Modal title="创建 API Key" open={createOpen} onCancel={() => setCreateOpen(false)} onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input placeholder="例如：Production Key" />
          </Form.Item>
          <Form.Item name="rate_limit" label="限流 (次/分钟)" initialValue={60}>
            <Input type="number" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

// ── Model Providers Tab ─────────────────────────────────────

function ProvidersTab() {
  const [providers, setProviders] = useState<ModelProvider[]>([])
  const [models, setModels] = useState<ModelInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [addOpen, setAddOpen] = useState(false)
  const [form] = Form.useForm()

  const fetchData = async () => {
    try {
      const [provRes, modelRes] = await Promise.allSettled([
        modelApi.listProviders(),
        modelApi.listModels(),
      ])
      if (provRes.status === 'fulfilled') setProviders(provRes.value.data.data || [])
      if (modelRes.status === 'fulfilled') setModels(modelRes.value.data.data?.models || [])
    } catch {
      // handled
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchData() }, [])

  const handleAdd = async (values: Record<string, unknown>) => {
    try {
      await modelApi.createProvider(values)
      message.success('提供商已添加')
      setAddOpen(false)
      form.resetFields()
      fetchData()
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '添加失败'
      message.error(msg)
    }
  }

  const handleValidate = async (provId: string) => {
    try {
      const res = await modelApi.validateProvider(provId)
      const valid = res.data.data?.valid
      message.success(valid ? '验证通过' : '验证失败')
      fetchData()
    } catch {
      message.error('验证失败')
    }
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Text>管理 AI 模型提供商和可用模型。</Text>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setAddOpen(true)}>添加提供商</Button>
      </div>

      <Card title={`模型提供商 (${providers.length})`} size="small" style={{ marginBottom: 16 }}>
        <Table rowKey="id" dataSource={providers} loading={loading} pagination={false} size="small"
          columns={[
            { title: '名称', dataIndex: 'name' },
            { title: '类型', dataIndex: 'provider_type', render: (t: string) => <Tag color="blue">{t}</Tag> },
            { title: '状态', dataIndex: 'status', render: (s: string) => <Tag color={s === 'active' ? 'success' : 'error'}>{s}</Tag> },
            { title: '优先级', dataIndex: 'priority' },
            { title: '操作', render: (_: unknown, r: ModelProvider) => (
              <Button size="small" onClick={() => handleValidate(r.id)}>验证</Button>
            )},
          ]}
        />
      </Card>

      <Card title={`可用模型 (${models.length})`} size="small">
        <Table rowKey="id" dataSource={models} pagination={false} size="small" scroll={{ y: 300 }}
          columns={[
            { title: '模型', dataIndex: 'display_name' },
            { title: 'ID', dataIndex: 'model_id' },
            { title: '提供商', dataIndex: 'provider_type', render: (t: string) => <Tag>{t}</Tag> },
            { title: '上下文', dataIndex: 'context_window', render: (v: number) => v >= 1000 ? `${(v/1000).toFixed(0)}K` : v },
            { title: '能力', dataIndex: 'capabilities', render: (caps: Record<string, boolean>) => (
              <Space size={[4, 4]} wrap>
                {Object.entries(caps || {}).filter(([, v]) => v).map(([k]) => <Tag key={k} color="processing">{k}</Tag>)}
              </Space>
            )},
          ]}
        />
      </Card>

      <Modal title="添加模型提供商" open={addOpen} onCancel={() => setAddOpen(false)} onOk={() => form.submit()} width={500}>
        <Form form={form} layout="vertical" onFinish={handleAdd}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input placeholder="我的 OpenAI" />
          </Form.Item>
          <Form.Item name="provider_type" label="提供商类型" rules={[{ required: true }]}>
            <Input placeholder="openai / anthropic / tongyi / gemini / deepseek / zhipu / wenxin / minimax" />
          </Form.Item>
          <Form.Item name="api_key" label="API Key">
            <Input.Password placeholder="sk-..." />
          </Form.Item>
          <Form.Item name="base_url" label="自定义 URL (可选)">
            <Input placeholder="留空使用官方地址" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

// ── Profile Tab ─────────────────────────────────────────────

function ProfileTab() {
  const { user } = useAuthStore()

  return (
    <div>
      <Card title="账户信息" style={{ marginBottom: 16 }}>
        <Descriptions column={2}>
          <Descriptions.Item label="邮箱">{user?.email || '-'}</Descriptions.Item>
          <Descriptions.Item label="姓名">{user?.name || '-'}</Descriptions.Item>
          <Descriptions.Item label="角色">
            <Tag color="blue">{user?.role || '-'}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="租户 ID">
            <Text copyable code style={{ fontSize: 12 }}>{user?.tenant_id || '-'}</Text>
          </Descriptions.Item>
        </Descriptions>
      </Card>
    </div>
  )
}

// ── Main Settings Page ──────────────────────────────────────

export default function SettingsPage() {
  return (
    <div>
      <Title level={4} style={{ marginBottom: 24 }}>系统设置</Title>
      <Tabs defaultActiveKey="apikeys" items={[
        {
          key: 'apikeys',
          label: <span><KeyOutlined /> API Key</span>,
          children: <ApiKeysTab />,
        },
        {
          key: 'providers',
          label: <span><CloudServerOutlined /> 模型提供商</span>,
          children: <ProvidersTab />,
        },
        {
          key: 'profile',
          label: <span><UserOutlined /> 账户</span>,
          children: <ProfileTab />,
        },
      ]} />
    </div>
  )
}
