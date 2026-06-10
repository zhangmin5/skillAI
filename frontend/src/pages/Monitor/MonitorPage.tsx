import { useEffect, useState, useMemo } from 'react'
import { Typography, Card, Table, Tag, Row, Col, Statistic, Select, Tabs, Space } from 'antd'
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
  DollarOutlined,
  CloudServerOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import ReactEChartsCore from 'echarts-for-react/lib/core'
import * as echarts from 'echarts/core'
import { LineChart, BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { monitorApi } from '../../api/client'
import type { DashboardData, MetricsData, Execution } from '../../api/types'

echarts.use([LineChart, BarChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer])

const { Title } = Typography

const statusTags: Record<string, { color: string; icon: React.ReactNode }> = {
  running: { color: 'processing', icon: <ClockCircleOutlined /> },
  success: { color: 'success', icon: <CheckCircleOutlined /> },
  failed: { color: 'error', icon: <CloseCircleOutlined /> },
  cancelled: { color: 'warning', icon: null },
}

const statusLabel: Record<string, string> = { running: '运行中', success: '成功', failed: '失败', cancelled: '已取消' }

export default function MonitorPage() {
  const [executions, setExecutions] = useState<Execution[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [dashboard, setDashboard] = useState<DashboardData | null>(null)
  const [metrics, setMetrics] = useState<MetricsData | null>(null)
  const [typeFilter, setTypeFilter] = useState<string>('all')
  const [statusFilter, setStatusFilter] = useState<string>('all')

  useEffect(() => {
    monitorApi.dashboard()
      .then((res) => setDashboard(res.data.data))
      .catch(() => {})
  }, [])

  useEffect(() => {
    monitorApi.metrics({ period: '7d' })
      .then((res) => setMetrics(res.data.data as MetricsData))
      .catch(() => {})
  }, [])

  const fetchExecutions = async (p = page) => {
    try {
      const params: Record<string, unknown> = { page: p, page_size: 20 }
      if (typeFilter !== 'all') params.target_type = typeFilter
      if (statusFilter !== 'all') params.status = statusFilter
      const res = await monitorApi.executions(params)
      const d = res.data.data
      setExecutions(d.items || [])
      setTotal(d.total || 0)
    } catch {
      // Silently handle — empty state shown
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchExecutions() }, [page, typeFilter, statusFilter])

  // Build chart data from metrics API
  const chartData = useMemo(() => {
    if (!metrics || !metrics.timestamps?.length) {
      // No data — return empty
      return { days: [] as string[], calls: [] as number[], tokens: [] as number[], costs: [] as number[], success: [] as number[], errors: [] as number[] }
    }
    const days = metrics.timestamps.map((t) => {
      try { return new Date(t).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' }) } catch { return t }
    })
    return {
      days,
      calls: metrics.calls || [],
      tokens: metrics.tokens || [],
      costs: metrics.costs || [],
      success: metrics.success || [],
      errors: metrics.errors || [],
    }
  }, [metrics])

  const callsChart = {
    tooltip: { trigger: 'axis' as const },
    legend: { data: ['总调用', '成功', '失败'] },
    grid: { left: 50, right: 20, top: 40, bottom: 30 },
    xAxis: { type: 'category' as const, data: chartData.days },
    yAxis: { type: 'value' as const },
    series: [
      { name: '总调用', type: 'bar', data: chartData.calls, itemStyle: { color: '#1677ff', borderRadius: [3, 3, 0, 0] } },
      { name: '成功', type: 'line', smooth: true, data: chartData.success, lineStyle: { color: '#52c41a' }, itemStyle: { color: '#52c41a' } },
      { name: '失败', type: 'line', smooth: true, data: chartData.errors, lineStyle: { color: '#ff4d4f' }, itemStyle: { color: '#ff4d4f' } },
    ],
  }

  const tokensChart = {
    tooltip: { trigger: 'axis' as const, formatter: (params: { axisValue: string; marker: string; seriesName: string; value: number | string }[]) => {
      let s = `${params[0].axisValue}<br/>`
      params.forEach((p) => { s += `${p.marker} ${p.seriesName}: ${Number(p.value).toLocaleString()}<br/>` })
      return s
    }},
    legend: { data: ['Token 消耗', '费用 ($)'] },
    grid: { left: 60, right: 60, top: 40, bottom: 30 },
    xAxis: { type: 'category' as const, data: chartData.days },
    yAxis: [
      { type: 'value' as const, name: 'Tokens', axisLabel: { formatter: (v: number) => v >= 1000 ? `${(v/1000).toFixed(0)}K` : v } },
      { type: 'value' as const, name: 'USD ($)', position: 'right' as const },
    ],
    series: [
      { name: 'Token 消耗', type: 'bar', data: chartData.tokens, yAxisIndex: 0,
        itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#722ed1' }, { offset: 1, color: '#b37feb' }]), borderRadius: [3, 3, 0, 0] } },
      { name: '费用 ($)', type: 'line', smooth: true, data: chartData.costs, yAxisIndex: 1,
        lineStyle: { color: '#faad14', width: 2 }, itemStyle: { color: '#faad14' },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(250, 173, 20, 0.3)' }, { offset: 1, color: 'rgba(250, 173, 20, 0.02)' }]) } },
    ],
  }

  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 90, render: (id: string) => id?.slice(0, 8) },
    { title: '类型', dataIndex: 'target_type', key: 'type', width: 90,
      render: (t: string) => {
        const map: Record<string, string> = { skill: '技能', workflow: '工作流', agent: 'Agent' }
        const colors: Record<string, string> = { skill: 'blue', workflow: 'purple', agent: 'green' }
        return <Tag color={colors[t]}>{map[t] || t}</Tag>
      }},
    { title: '触发方式', dataIndex: 'trigger_type', key: 'trigger', width: 90 },
    { title: '状态', dataIndex: 'status', key: 'status', width: 100,
      render: (s: string) => {
        const cfg = statusTags[s] || { color: 'default', icon: null }
        return <Tag icon={cfg.icon} color={cfg.color}>{statusLabel[s] || s}</Tag>
      }},
    { title: 'Token', dataIndex: 'tokens_used', key: 'tokens', width: 100,
      render: (v: number) => v?.toLocaleString() },
    { title: '费用', dataIndex: 'cost', key: 'cost', width: 100,
      render: (c: number) => `$${(c ?? 0).toFixed(4)}` },
    { title: '开始时间', dataIndex: 'started_at', key: 'start', width: 170,
      render: (t: string) => t?.slice(0, 19).replace('T', ' ') },
    { title: '错误', dataIndex: 'error', key: 'error', ellipsis: true },
  ]

  return (
    <div>
      <Title level={4} style={{ marginBottom: 24 }}>监控中心</Title>

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={12} sm={6}>
          <Card size="small">
            <Statistic title="总调用" value={dashboard?.total_calls ?? 0} prefix={<ThunderboltOutlined />}
              valueStyle={{ fontSize: 20, color: '#1677ff' }} />
          </Card>
        </Col>
        <Col xs={12} sm={6}>
          <Card size="small">
            <Statistic title="成功率" value={dashboard?.success_rate ?? 0} suffix="%" prefix={<CheckCircleOutlined />}
              valueStyle={{ fontSize: 20, color: '#52c41a' }} />
          </Card>
        </Col>
        <Col xs={12} sm={6}>
          <Card size="small">
            <Statistic title="总 Token" value={dashboard?.total_tokens ?? 0} prefix={<CloudServerOutlined />}
              valueStyle={{ fontSize: 20 }} />
          </Card>
        </Col>
        <Col xs={12} sm={6}>
          <Card size="small">
            <Statistic title="总费用" value={dashboard?.total_cost ?? 0} precision={2} prefix={<DollarOutlined />}
              valueStyle={{ fontSize: 20, color: '#722ed1' }} />
          </Card>
        </Col>
      </Row>

      <Card style={{ marginBottom: 16 }}>
        <Tabs defaultActiveKey="calls" items={[
          { key: 'calls', label: '调用趋势', children: <ReactEChartsCore echarts={echarts} option={callsChart} style={{ height: 320 }} /> },
          { key: 'tokens', label: 'Token & 费用', children: <ReactEChartsCore echarts={echarts} option={tokensChart} style={{ height: 320 }} /> },
        ]} />
      </Card>

      <Card title="执行历史" extra={
        <Space>
          <Select value={typeFilter} style={{ width: 120 }} size="small" onChange={setTypeFilter} options={[
            { value: 'all', label: '全部类型' },
            { value: 'skill', label: '技能' },
            { value: 'workflow', label: '工作流' },
            { value: 'agent', label: 'Agent' },
          ]} />
          <Select value={statusFilter} style={{ width: 120 }} size="small" onChange={setStatusFilter} options={[
            { value: 'all', label: '全部状态' },
            { value: 'success', label: '成功' },
            { value: 'failed', label: '失败' },
            { value: 'running', label: '运行中' },
          ]} />
        </Space>
      }>
        <Table rowKey="id" columns={columns} dataSource={executions} loading={loading}
          pagination={{ current: page, total, pageSize: 20, onChange: setPage, showTotal: (t) => `共 ${t} 条` }}
          size="small" scroll={{ x: 900 }} />
      </Card>
    </div>
  )
}
