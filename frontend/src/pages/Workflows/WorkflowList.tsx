import { useEffect, useState } from 'react'
import { Table, Button, Space, Tag, Modal, Form, Input, Select, Typography, message } from 'antd'
import { PlusOutlined, EditOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { workflowApi } from '../../api/client'
import type { Workflow } from '../../api/types'

const { Title } = Typography

const statusColors: Record<string, string> = {
  draft: 'default',
  published: 'success',
  archived: 'warning',
}

export default function WorkflowList() {
  const [workflows, setWorkflows] = useState<Workflow[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [createOpen, setCreateOpen] = useState(false)
  const [form] = Form.useForm()
  const navigate = useNavigate()

  const fetchData = async (p = page) => {
    try {
      const res = await workflowApi.list({ page: p, page_size: 20 })
      const d = res.data.data
      setWorkflows(d.items || [])
      setTotal(d.total || 0)
    } catch { /* handled */ }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchData() }, [page])

  const handleCreate = async (values: Record<string, unknown>) => {
    const res = await workflowApi.create(values)
    message.success('工作流创建成功')
    setCreateOpen(false)
    form.resetFields()
    const newId = res.data.data?.id
    if (newId) navigate(`/workflows/${newId}/edit`)
    else fetchData()
  }

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name' },
    { title: '描述', dataIndex: 'description', key: 'description', ellipsis: true },
    {
      title: '状态', dataIndex: 'status', key: 'status',
      render: (s: string) => <Tag color={statusColors[s]}>{s}</Tag>,
    },
    { title: '触发方式', dataIndex: 'trigger_type', key: 'trigger_type' },
    { title: '版本', dataIndex: 'current_version', key: 'version' },
    {
      title: '操作', key: 'actions',
      render: (_: unknown, record: Workflow) => (
        <Space>
          <Button size="small" icon={<EditOutlined />} onClick={() => navigate(`/workflows/${record.id}/edit`)}>
            编辑
          </Button>
          <Button size="small" type="primary" icon={<PlayCircleOutlined />}
            onClick={() => { workflowApi.run(record.id); message.info('工作流已触发') }}>
            运行
          </Button>
          <Button size="small" onClick={() => navigate(`/workflows/${record.id}/runs`)}>
            历史
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Title level={4} style={{ margin: 0 }}>工作流管理</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          创建工作流
        </Button>
      </div>

      <Table rowKey="id" columns={columns} dataSource={workflows} loading={loading}
        pagination={{ current: page, total, pageSize: 20, onChange: setPage }} />

      <Modal title="创建工作流" open={createOpen} onCancel={() => setCreateOpen(false)} onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item name="trigger_type" label="触发方式" initialValue="manual">
            <Select options={[
              { value: 'manual', label: '手动触发' },
              { value: 'api', label: 'API 触发' },
              { value: 'schedule', label: '定时调度' },
              { value: 'webhook', label: 'Webhook' },
            ]} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
