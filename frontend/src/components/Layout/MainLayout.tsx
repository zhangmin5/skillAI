import { useState } from 'react'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import { Layout, Menu, Typography, Avatar, Dropdown, Space } from 'antd'
import {
  DashboardOutlined,
  AppstoreOutlined,
  ApartmentOutlined,
  RobotOutlined,
  CloudServerOutlined,
  MonitorOutlined,
  UserOutlined,
  LogoutOutlined,
  SettingOutlined,
} from '@ant-design/icons'
import type { MenuProps } from 'antd'
import { useAuthStore } from '../../stores/authStore'

const { Sider, Header, Content } = Layout
const { Text } = Typography

const menuItems: MenuProps['items'] = [
  { key: '/dashboard', icon: <DashboardOutlined />, label: '仪表盘' },
  { key: '/skills', icon: <AppstoreOutlined />, label: '技能管理' },
  { key: '/workflows', icon: <ApartmentOutlined />, label: '工作流' },
  { key: '/agents', icon: <RobotOutlined />, label: 'Agent' },
  { key: '/models', icon: <CloudServerOutlined />, label: '模型管理' },
  { key: '/monitor', icon: <MonitorOutlined />, label: '监控中心' },
  { key: '/settings', icon: <SettingOutlined />, label: '系统设置' },
]

/** Derive the top-level menu key that should be selected for a given path */
function getSelectedKey(pathname: string): string {
  // Match the first path segment (e.g. /workflows/:id/edit → /workflows)
  const segment = '/' + (pathname.split('/').filter(Boolean)[0] || 'dashboard')
  // Validate against known menu keys
  const knownKeys = ['/dashboard', '/skills', '/workflows', '/agents', '/models', '/monitor', '/settings']
  return knownKeys.includes(segment) ? segment : '/dashboard'
}

export default function MainLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const { user, logout } = useAuthStore()

  const displayName = user?.name || user?.email || 'User'
  const displayInitial = displayName.charAt(0).toUpperCase()

  const userMenuItems: MenuProps['items'] = [
    { key: 'profile', icon: <UserOutlined />, label: '个人信息' },
    { key: 'settings', icon: <SettingOutlined />, label: '系统设置' },
    { type: 'divider' },
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: '退出登录',
      danger: true,
    },
  ]

  const handleUserMenu: MenuProps['onClick'] = ({ key }) => {
    if (key === 'logout') {
      logout()
      navigate('/login')
    } else if (key === 'settings') {
      navigate('/settings')
    } else if (key === 'profile') {
      navigate('/settings')
    }
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        theme="light"
        style={{ borderRight: '1px solid #f0f0f0' }}
      >
        <div
          style={{
            height: 56,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            borderBottom: '1px solid #f0f0f0',
          }}
        >
          <Text strong style={{ fontSize: collapsed ? 16 : 20, color: '#1677ff' }}>
            {collapsed ? 'S' : 'SkillAI'}
          </Text>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[getSelectedKey(location.pathname)]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
          style={{ borderRight: 0 }}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            height: 56,
            background: '#fff',
            padding: '0 24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'flex-end',
            borderBottom: '1px solid #f0f0f0',
          }}
        >
          <Dropdown menu={{ items: userMenuItems, onClick: handleUserMenu }} placement="bottomRight">
            <Space style={{ cursor: 'pointer' }}>
              <Avatar size="small" style={{ backgroundColor: '#1677ff' }}>
                {displayInitial}
              </Avatar>
              <Text>{displayName}</Text>
            </Space>
          </Dropdown>
        </Header>
        <Content style={{ margin: 16, padding: 24, background: '#fff', borderRadius: 8, minHeight: 'auto' }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
