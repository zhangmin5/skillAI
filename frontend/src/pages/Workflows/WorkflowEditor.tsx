import { useCallback, useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { Button, Space, Typography, Drawer, Form, Input, Select, message, Spin } from 'antd'
import { ArrowLeftOutlined, SaveOutlined, PlayCircleOutlined } from '@ant-design/icons'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  addEdge,
  useNodesState,
  useEdgesState,
  type OnConnect,
  type Node,
  type Edge,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { workflowApi } from '../../api/client'
import type { Workflow } from '../../api/types'

const { Title } = Typography

// Custom node types
const nodeTypes = {
  llm: LLMNode,
  tool: ToolNode,
  condition: ConditionNode,
  transform: TransformNode,
  io: IONode,
}

function LLMNode({ data }: { data: { label: string } }) {
  return (
    <div style={{ padding: '10px 16px', background: '#e6f4ff', border: '1px solid #1677ff', borderRadius: 8, minWidth: 140 }}>
      <div style={{ fontSize: 12, color: '#1677ff', marginBottom: 4 }}>🤖 LLM</div>
      <div style={{ fontWeight: 500 }}>{data.label}</div>
    </div>
  )
}

function ToolNode({ data }: { data: { label: string } }) {
  return (
    <div style={{ padding: '10px 16px', background: '#f6ffed', border: '1px solid #52c41a', borderRadius: 8, minWidth: 140 }}>
      <div style={{ fontSize: 12, color: '#52c41a', marginBottom: 4 }}>🔧 Tool</div>
      <div style={{ fontWeight: 500 }}>{data.label}</div>
    </div>
  )
}

function ConditionNode({ data }: { data: { label: string } }) {
  return (
    <div style={{ padding: '10px 16px', background: '#fff7e6', border: '1px solid #faad14', borderRadius: 8, minWidth: 140 }}>
      <div style={{ fontSize: 12, color: '#faad14', marginBottom: 4 }}>🔀 Condition</div>
      <div style={{ fontWeight: 500 }}>{data.label}</div>
    </div>
  )
}

function TransformNode({ data }: { data: { label: string } }) {
  return (
    <div style={{ padding: '10px 16px', background: '#f9f0ff', border: '1px solid #722ed1', borderRadius: 8, minWidth: 140 }}>
      <div style={{ fontSize: 12, color: '#722ed1', marginBottom: 4 }}>⚡ Transform</div>
      <div style={{ fontWeight: 500 }}>{data.label}</div>
    </div>
  )
}

function IONode({ data }: { data: { label: string } }) {
  return (
    <div style={{ padding: '10px 16px', background: '#f0f0f0', border: '1px solid #8c8c8c', borderRadius: 8, minWidth: 140 }}>
      <div style={{ fontSize: 12, color: '#595959', marginBottom: 4 }}>📥 I/O</div>
      <div style={{ fontWeight: 500 }}>{data.label}</div>
    </div>
  )
}

const defaultNodes: Node[] = [
  { id: '1', type: 'io', position: { x: 250, y: 0 }, data: { label: '输入' } },
  { id: '2', type: 'llm', position: { x: 250, y: 120 }, data: { label: 'LLM 处理' } },
  { id: '3', type: 'io', position: { x: 250, y: 240 }, data: { label: '输出' } },
]

const defaultEdges: Edge[] = [
  { id: 'e1-2', source: '1', target: '2', animated: true },
  { id: 'e2-3', source: '2', target: '3', animated: true },
]

export default function WorkflowEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [nodes, setNodes, onNodesChange] = useNodesState(defaultNodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState(defaultEdges)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [selectedNode, setSelectedNode] = useState<Node | null>(null)
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [running, setRunning] = useState(false)
  const [workflowName, setWorkflowName] = useState<string>('')

  // Load existing workflow if editing (id !== 'new')
  useEffect(() => {
    if (!id || id === 'new') return
    setLoading(true)
    workflowApi.get(id)
      .then((res) => {
        const wf: Workflow = res.data.data
        setWorkflowName(wf.name)
        if (wf.dag_config?.nodes?.length > 0) {
          const loadedNodes: Node[] = wf.dag_config.nodes.map((n) => ({
            id: n.id,
            type: n.type || 'io',
            position: n.position,
            data: n.config as { label: string } || { label: n.id },
          }))
          const loadedEdges: Edge[] = wf.dag_config.edges.map((e) => ({
            id: e.id,
            source: e.source,
            target: e.target,
            animated: true,
          }))
          setNodes(loadedNodes)
          setEdges(loadedEdges)
        }
      })
      .catch((err) => {
        message.error('加载工作流失败: ' + (err.response?.data?.detail || err.message))
      })
      .finally(() => setLoading(false))
  }, [id, setNodes, setEdges])

  const onConnect: OnConnect = useCallback(
    (params) => setEdges((eds) => addEdge({ ...params, animated: true }, eds)),
    [setEdges],
  )

  const addNode = (type: string, label: string) => {
    const newNode: Node = {
      id: `${Date.now()}`,
      type,
      position: { x: Math.random() * 400 + 100, y: Math.random() * 300 + 100 },
      data: { label },
    }
    setNodes((nds) => [...nds, newNode])
  }

  const handleNodeClick = (_: React.MouseEvent, node: Node) => {
    setSelectedNode(node)
    form.setFieldsValue({ label: node.data.label })
    setDrawerOpen(true)
  }

  const buildDagConfig = () => ({
    nodes: nodes.map((n) => ({ id: n.id, type: n.type, position: n.position, config: n.data })),
    edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
  })

  const handleSave = async () => {
    setSaving(true)
    const dagConfig = buildDagConfig()
    try {
      if (id && id !== 'new') {
        // Update existing workflow
        await workflowApi.update(id, { dag_config: dagConfig, name: workflowName || undefined })
      } else {
        // Create new workflow
        const res = await workflowApi.create({
          name: workflowName || '未命名工作流',
          dag_config: dagConfig,
        })
        const newId = res.data.data?.id
        if (newId) {
          // Navigate to the edit URL so subsequent saves use update
          navigate(`/workflows/${newId}/edit`, { replace: true })
        }
      }
      message.success('工作流已保存')
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '保存失败'
      message.error(msg)
    } finally {
      setSaving(false)
    }
  }

  const handleRun = async () => {
    if (!id || id === 'new') {
      message.warning('请先保存工作流后再运行')
      return
    }
    setRunning(true)
    try {
      const res = await workflowApi.run(id)
      const executionId = res.data.data?.id
      message.success('工作流已触发运行')
      if (executionId) {
        // Navigate to the execution detail or workflow runs
        navigate(`/workflows/${id}/runs`)
      }
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '运行失败'
      message.error(msg)
    } finally {
      setRunning(false)
    }
  }

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />

  return (
    <div style={{ height: 'calc(100vh - 120px)', display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
        <Space>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/workflows')}>返回</Button>
          <Title level={4} style={{ margin: 0 }}>
            工作流编辑器 {id && id !== 'new' ? `#${id.slice(0, 8)}` : ''}
          </Title>
        </Space>
        <Space>
          <Input
            placeholder="工作流名称"
            value={workflowName}
            onChange={(e) => setWorkflowName(e.target.value)}
            style={{ width: 180 }}
          />
          <Button onClick={() => addNode('llm', 'LLM 节点')}>+ LLM</Button>
          <Button onClick={() => addNode('tool', '工具节点')}>+ Tool</Button>
          <Button onClick={() => addNode('condition', '条件判断')}>+ Condition</Button>
          <Button onClick={() => addNode('transform', '数据转换')}>+ Transform</Button>
          <Button icon={<SaveOutlined />} type="primary" onClick={handleSave} loading={saving}>保存</Button>
          <Button icon={<PlayCircleOutlined />} type="primary" style={{ background: '#52c41a' }} onClick={handleRun} loading={running}>运行</Button>
        </Space>
      </div>

      <div style={{ flex: 1, border: '1px solid #e8e8e8', borderRadius: 8 }}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onNodeClick={handleNodeClick}
          nodeTypes={nodeTypes}
          fitView
        >
          <Background />
          <Controls />
          <MiniMap />
        </ReactFlow>
      </div>

      <Drawer title="节点属性" open={drawerOpen} onClose={() => setDrawerOpen(false)} width={360}>
        {selectedNode && (
          <Form form={form} layout="vertical">
            <Form.Item name="label" label="名称">
              <Input />
            </Form.Item>
            <Form.Item label="类型">
              <Select value={selectedNode.type} disabled options={[
                { value: 'llm', label: 'LLM 调用' },
                { value: 'tool', label: '工具调用' },
                { value: 'condition', label: '条件判断' },
                { value: 'transform', label: '数据转换' },
                { value: 'io', label: '输入/输出' },
              ]} />
            </Form.Item>
          </Form>
        )}
      </Drawer>
    </div>
  )
}
