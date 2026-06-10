import { useEffect, useState, useMemo } from 'react'
import { Row, Col, Card, Statistic, Typography, Spin, Tag, Table, Progress } from 'antd'
import {
  AppstoreOutlined,
  ApartmentOutlined,
  RobotOutlined,
  CloudServerOutlined,
  ThunderboltOutlined,
  DollarOutlined,
  CheckCircleOutlined,
  RiseOutlined,
  ArrowUpOutlined,
} from '@ant-design/icons'
import ReactEChartsCore from 'echarts-for-react/lib/core'
import * as echarts from 'echarts/core'
import { LineChart, BarChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  TitleComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { monitorApi, executionApi } from '../../api/client'
import type { DashboardData, MetricsData, Execution } from '../../api/types'

echarts.use([LineChart, BarChart, PieChart, GridComponent, TooltipComponent, LegendComponent, TitleComponent, CanvasRenderer])

const { Title } = Typography

const statusColors: Record<string, string> = { success: '#52c41a', running: '#1677ff', failed: '#ff4d4f' }
const statusLabel: Record<string, string> = { success: '成功', running: '运行中', failed: '失败' }

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [metrics, setMetrics] = useState<MetricsData | null>(null)
  const [recentExecutions, setRecentExecutions] = useState<Execution[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        // Fetch dashboard stats, metrics for charts, and recent executions in parallel
        const [dashRes, metricsRes, execRes] = await Promise.allSettled([
          monitorApi.dashboard(),
          monitorApi.metrics({ period: '24h' }),
          executionApi.list({ page: 1, page_size: 5 }),
        ])

        if (dashRes.status === 'fulfilled') setData(dashRes.value.data.data)
        // NOTE: If the backend /monitor/metrics endpoint does not exist or returns different shape,
        // the charts will show empty data gracefully.
        if (metricsRes.status === 'fulfilled') setMetrics(metricsRes.value.data.data as MetricsData)
        if (execRes.status === 'fulfilled') {
          const d = execRes.value.data.data
          setRecentExecutions(d.items || [])
        }
      } catch {
        // Silently fall back to empty state — the UI handles null data gracefully
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  // Build chart data from metrics API or fall back to empty arrays
  const chartData = useMemo(() => {
    if (metrics && metrics.timestamps?.length > 0) {
      return {
        hours: metrics.timestamps,
        calls: metrics.calls || [],
        tokens: metrics.tokens || [],
        costs: metrics.costs || [],
      }
    }
    // No data available — show empty charts
    return { hours: [] as string[], calls: [] as number[], tokens: [] as number[], costs: [] as number[] }
  }, [metrics])

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />

  const callTrendOption = {
    tooltip: { trigger: 'axis' as const },
    grid: { left: 50, right: 20, top: 30, bottom: 30 },
    xAxis: { type: 'category' as const, data: chartData.hours, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value' as const, axisLabel: { fontSize: 10 } },
    series: [{
      name: '调用量', type: 'line', smooth: true, data: chartData.calls,
      areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
        { offset: 0, color: 'rgba(22, 119, 255, 0.3)' },
        { offset: 1, color: 'rgba(22, 119, 255, 0.02)' },
      ])},
      lineStyle: { color: '#1677ff', width: 2 },
      itemStyle: { color: '#1677ff' },
    }],
  }

  const tokenTrendOption = {
    tooltip: { trigger: 'axis' as const },
    grid: { left: 60, right: 20, top: 30, bottom: 30 },
    xAxis: { type: 'category' as const, data: chartData.hours, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value' as const, axisLabel: { fontSize: 10, formatter: (v: number) => v >= 1000 ? `${(v/1000).toFixed(0)}K` : v } },
    series: [{
      name: 'Token 消耗', type: 'bar', data: chartData.tokens,
      itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
        { offset: 0, color: '#722ed1' },
        { offset: 1, color: '#b37feb' },
      ]), borderRadius: [4, 4, 0, 0] },
    }],
  }

  // NOTE: /monitor/metrics does not return model distribution data.
  // If the backend adds this, update this section accordingly.
  const modelPieOption = {
    tooltip: { trigger: 'item' as const, formatter: '{b}: {c} ({d}%)' },
    legend: { orient: 'vertical' as const, right: 10, top: 'center', textStyle: { fontSize: 12 } },
    series: [{
      type: 'pie', radius: ['40%', '70%'], center: ['35%', '50%'],
      avoidLabelOverlap: false,
      itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 14, fontWeight: 'bold' } },
      data: [], // Will be populated when backend provides model distribution data
      color: ['#1677ff', '#722ed1', '#faad14', '#13c2c2', '#52c41a'],
    }],
  }

  const executionColumns = [
    { title: 'ID', dataIndex: 'id', key: 'id', render: (id: string) => id?.slice(0, 8) ?? '-' },
    { title: '类型', dataIndex: 'target_type', key: 'type', render: (t: string) => {
      const map: Record<string, string> = { skill: 'blue', workflow: 'purple', agent: 'green' }
      return <Tag color={map[t]}>{t}</Tag>
    }},
    { title: '状态', dataIndex: 'status', key: 'status', render: (s: string) => (
      <Tag color={statusColors[s]}>{statusLabel[s] || s}</Tag>
    )},
    { title: 'Token', dataIndex: 'tokens_used', key: 'tokens', render: (v: number) => v?.toLocaleString() ?? '-' },
    { title: '费用 ($)', dataIndex: 'cost', key: 'cost', render: (v: number) => (v ?? 0).toFixed(4) },
    { title: '开始时间', dataIndex: 'started_at', key: 'start', render: (t: string) => t ? t.slice(0, 19).replace('T', ' ') : '-' },
  ]

  const quotaPercent = data ? Math.min(100, Math.round((data.total_tokens / 10000000) * 100)) : 0

  return (
    <div>
      <Title level={4} style={{ marginBottom: 24 }}>仪表盘</Title>

      {/* Top Stats */}
      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <Card hoverable>
            <Statistic title="总调用量" value={data?.total_calls ?? 0} prefix={<ThunderboltOutlined />}
              valueStyle={{ color: '#1677ff' }} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card hoverable>
            <Statistic title="今日调用" value={data?.calls_today ?? 0} prefix={<RiseOutlined />}
              suffix={data?.calls_today ? <span style={{ fontSize: 14, color: '#52c41a' }}><ArrowUpOutlined /></span> : undefined}
              valueStyle={{ color: '#52c41a' }} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card hoverable>
            <Statistic title="成功率" value={data?.success_rate ?? 0} suffix="%" prefix={<CheckCircleOutlined />}
              valueStyle={{ color: data?.success_rate && data.success_rate > 95 ? '#52c41a' : '#faad14' }} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card hoverable>
            <Statistic title="总费用 (USD)" value={data?.total_cost ?? 0} precision={2} prefix={<DollarOutlined />}
              valueStyle={{ color: '#722ed1' }} />
          </Card>
        </Col>
      </Row>

      {/* Resource Stats */}
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic title="活跃技能" value={data?.active_skills ?? 0} prefix={<AppstoreOutlined style={{ color: '#1677ff' }} />} />
          </Card>
        </Col>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic title="活跃工作流" value={data?.active_workflows ?? 0} prefix={<ApartmentOutlined style={{ color: '#722ed1' }} />} />
          </Card>
        </Col>
        <Col xs={24} sm={8}>
          <Card>
            <Statistic title="活跃 Agent" value={data?.active_agents ?? 0} prefix={<RobotOutlined style={{ color: '#52c41a' }} />} />
          </Card>
        </Col>
      </Row>

      {/* Token Quota */}
      <Card title="Token 配额使用" style={{ marginTop: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <Progress type="dashboard" percent={quotaPercent}
            strokeColor={quotaPercent > 80 ? '#ff4d4f' : quotaPercent > 60 ? '#faad14' : '#1677ff'}
            format={() => `${quotaPercent}%`} size={120} />
          <div>
            <div style={{ fontSize: 24, fontWeight: 600 }}>{(data?.total_tokens ?? 0).toLocaleString()}</div>
            <div style={{ color: '#999' }}>已使用 / 10,000,000 总配额</div>
            <div style={{ marginTop: 8 }}>
              <Tag icon={<CloudServerOutlined />} color="blue">今日: {(data?.tokens_today ?? 0).toLocaleString()} tokens</Tag>
            </div>
          </div>
        </div>
      </Card>

      {/* Charts Row */}
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={12}>
          <Card title="调用趋势">
            <ReactEChartsCore echarts={echarts} option={callTrendOption} style={{ height: 280 }} />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="Token 消耗趋势">
            <ReactEChartsCore echarts={echarts} option={tokenTrendOption} style={{ height: 280 }} />
          </Card>
        </Col>
      </Row>

      {/* Model Distribution + Recent Executions */}
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={10}>
          <Card title="模型调用分布">
            <ReactEChartsCore echarts={echarts} option={modelPieOption} style={{ height: 300 }} />
          </Card>
        </Col>
        <Col xs={24} lg={14}>
          <Card title="最近执行" extra={<a href="/monitor">查看全部</a>}>
            <Table columns={executionColumns} dataSource={recentExecutions} rowKey="id" pagination={false} size="small" />
          </Card>
        </Col>
      </Row>
    </div>
  )
}
