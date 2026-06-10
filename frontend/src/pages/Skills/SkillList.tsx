import { useEffect, useState } from 'react'
import { Table, Button, Space, Tag, Modal, Form, Input, Select, Typography, message } from 'antd'
import { PlusOutlined, PlayCircleOutlined, HistoryOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { skillApi } from '../../api/client'
import type { Skill } from '../../api/types'
import SkillInvokeModal from './SkillInvokeModal'

const { Title } = Typography

const typeColors: Record<string, string> = {
  workflow: 'blue',
  agent: 'green',
  api: 'orange',
}

const statusColors: Record<string, string> = {
  draft: 'default',
  published: 'success',
  archived: 'warning',
}

export default function SkillList() {
  const [skills, setSkills] = useState<Skill[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [createOpen, setCreateOpen] = useState(false)
  const [invokeOpen, setInvokeOpen] = useState(false)
  const [selectedSkill, setSelectedSkill] = useState<Skill | null>(null)
  const [form] = Form.useForm()
  const navigate = useNavigate()

  const fetchSkills = async (p = page) => {
    try {
      const res = await skillApi.list({ page: p, page_size: 20 })
      const d = res.data.data
      setSkills(d.items || [])
      setTotal(d.total || 0)
    } catch { /* handled by interceptor */ }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchSkills() }, [page])

  const handleCreate = async (values: Record<string, unknown>) => {
    await skillApi.create(values)
    message.success('技能创建成功')
    setCreateOpen(false)
    form.resetFields()
    fetchSkills()
  }

  const handleInvoke = (skill: Skill) => {
    setSelectedSkill(skill)
    setInvokeOpen(true)
  }

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name' },
    { title: '描述', dataIndex: 'description', key: 'description', ellipsis: true },
    {
      title: '类型', dataIndex: 'type', key: 'type',
      render: (type: string) => <Tag color={typeColors[type]}>{type.toUpperCase()}</Tag>,
    },
    { title: '分类', dataIndex: 'category', key: 'category' },
    {
      title: '状态', dataIndex: 'status', key: 'status',
      render: (status: string) => <Tag color={statusColors[status]}>{status}</Tag>,
    },
    { title: '版本', dataIndex: 'current_version', key: 'version' },
    {
      title: '操作', key: 'actions',
      render: (_: unknown, record: Skill) => (
        <Space>
          <Button size="small" onClick={() => navigate(`/workflows/${record.id}/edit`)}>编辑</Button>
          <Button
            size="small"
            type="primary"
            icon={<PlayCircleOutlined />}
            onClick={() => handleInvoke(record)}
          >
            调用
          </Button>
          <Button
            size="small"
            icon={<HistoryOutlined />}
            onClick={() => navigate(`/monitor?target_type=skill&target_id=${record.id}`)}
          >
            历史
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
        <Title level={4} style={{ margin: 0 }}>技能管理</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          创建技能
        </Button>
      </div>

      <Table
        rowKey="id"
        columns={columns}
        dataSource={skills}
        loading={loading}
        pagination={{ current: page, total, pageSize: 20, onChange: setPage }}
      />

      {/* Create Skill Modal */}
      <Modal title="创建技能" open={createOpen} onCancel={() => setCreateOpen(false)} onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="name" label="名称" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item name="type" label="类型" rules={[{ required: true }]} initialValue="api">
            <Select options={[
              { value: 'api', label: 'API 调用' },
              { value: 'workflow', label: '工作流' },
              { value: 'agent', label: 'Agent' },
            ]} />
          </Form.Item>
          <Form.Item name="category" label="分类">
            <Input placeholder="例如：文本生成、数据处理" />
          </Form.Item>
          <Form.Item name="visibility" label="可见性" initialValue="private">
            <Select options={[
              { value: 'private', label: '私有' },
              { value: 'tenant', label: '租户内可见' },
              { value: 'public', label: '公开' },
            ]} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Invoke Skill Modal */}
      {selectedSkill && (
        <SkillInvokeModal
          skill={selectedSkill}
          open={invokeOpen}
          onClose={() => {
            setInvokeOpen(false)
            setSelectedSkill(null)
          }}
        />
      )}
    </div>
  )
}
