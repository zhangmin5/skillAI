import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, Form, Input, Button, Typography, Tabs, message } from 'antd'
import { UserOutlined, LockOutlined, MailOutlined, BankOutlined } from '@ant-design/icons'
import { useAuthStore } from '../../stores/authStore'

const { Title, Text } = Typography

export default function LoginPage() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [activeTab, setActiveTab] = useState('login')
  const { login, register } = useAuthStore()

  const handleLogin = async (values: { email: string; password: string }) => {
    setLoading(true)
    try {
      await login(values.email, values.password)
      message.success('登录成功')
      navigate('/dashboard')
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '登录失败'
      message.error(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async (values: { tenant_name: string; email: string; password: string; name: string }) => {
    setLoading(true)
    try {
      await register(values)
      message.success('注册成功')
      navigate('/dashboard')
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '注册失败'
      message.error(msg)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    }}>
      <Card style={{ width: 420, borderRadius: 12, boxShadow: '0 8px 40px rgba(0,0,0,0.12)' }}>
        <div style={{ textAlign: 'center', marginBottom: 24 }}>
          <Title level={2} style={{ color: '#1677ff', margin: 0 }}>SkillAI</Title>
          <Text type="secondary">AI 技能中台管理平台</Text>
        </div>

        <Tabs activeKey={activeTab} onChange={setActiveTab} centered items={[
          {
            key: 'login',
            label: '登录',
            children: (
              <Form layout="vertical" onFinish={handleLogin}>
                <Form.Item name="email" rules={[{ required: true, message: '请输入邮箱' }]}>
                  <Input prefix={<MailOutlined />} placeholder="邮箱" size="large" />
                </Form.Item>
                <Form.Item name="password" rules={[{ required: true, message: '请输入密码' }]}>
                  <Input.Password prefix={<LockOutlined />} placeholder="密码" size="large" />
                </Form.Item>
                <Button type="primary" htmlType="submit" block size="large" loading={loading}>
                  登录
                </Button>
              </Form>
            ),
          },
          {
            key: 'register',
            label: '注册',
            children: (
              <Form layout="vertical" onFinish={handleRegister}>
                <Form.Item name="tenant_name" rules={[{ required: true, message: '请输入企业名称' }]}>
                  <Input prefix={<BankOutlined />} placeholder="企业名称" size="large" />
                </Form.Item>
                <Form.Item name="name" rules={[{ required: true, message: '请输入姓名' }]}>
                  <Input prefix={<UserOutlined />} placeholder="您的姓名" size="large" />
                </Form.Item>
                <Form.Item name="email" rules={[{ required: true, type: 'email', message: '请输入有效邮箱' }]}>
                  <Input prefix={<MailOutlined />} placeholder="邮箱" size="large" />
                </Form.Item>
                <Form.Item name="password" rules={[{ required: true, min: 8, message: '密码至少 8 位' }]}>
                  <Input.Password prefix={<LockOutlined />} placeholder="密码 (至少 8 位)" size="large" />
                </Form.Item>
                <Button type="primary" htmlType="submit" block size="large" loading={loading}>
                  注册
                </Button>
              </Form>
            ),
          },
        ]} />
      </Card>
    </div>
  )
}
