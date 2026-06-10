import { ReactNode } from 'react'
import { Breadcrumb, Typography, Space } from 'antd'
import { HomeOutlined } from '@ant-design/icons'
import { useLocation, Link } from 'react-router-dom'

const { Title } = Typography

interface Props {
  title?: string
  subtitle?: string
  extra?: ReactNode
  children: ReactNode
}

const pathMap: Record<string, string> = {
  '/dashboard': '仪表盘',
  '/skills': '技能管理',
  '/workflows': '工作流',
  '/agents': 'Agent',
  '/models': '模型管理',
  '/monitor': '监控中心',
  '/settings': '系统设置',
}

export default function PageContainer({ title, subtitle, extra, children }: Props) {
  const location = useLocation()
  const segments = location.pathname.split('/').filter(Boolean)

  const breadcrumbItems = [
    { title: <Link to="/dashboard"><HomeOutlined /></Link> },
    ...segments.map((seg, i) => {
      const path = '/' + segments.slice(0, i + 1).join('/')
      const label = pathMap[path] || seg
      const isLast = i === segments.length - 1
      return {
        title: isLast ? label : <Link to={path}>{label}</Link>,
      }
    }),
  ]

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div>
          <Breadcrumb items={breadcrumbItems} style={{ marginBottom: 4 }} />
          {title && <Title level={4} style={{ margin: 0 }}>{title}</Title>}
          {subtitle && <span style={{ color: '#999', fontSize: 13 }}>{subtitle}</span>}
        </div>
        {extra && <Space>{extra}</Space>}
      </div>
      {children}
    </div>
  )
}
