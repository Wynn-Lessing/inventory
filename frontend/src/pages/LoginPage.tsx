import { LockOutlined, UserOutlined } from '@ant-design/icons'
import { App as AntdApp, Button, Form, Input } from 'antd'
import { useState } from 'react'
import { api } from '../api'

export default function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const { message } = AntdApp.useApp()
  const [loading, setLoading] = useState(false)

  async function submit(values: { username: string; password: string }) {
    setLoading(true)
    try {
      const body = new URLSearchParams(values)
      const { data } = await api.post('/auth/login', body, { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } })
      localStorage.setItem('inventory-auth-token', data.access_token)
      localStorage.setItem('inventory-auth-user', JSON.stringify(data.user))
      onSuccess()
    } catch (error: any) {
      message.error(error.response?.data?.detail || '登录失败，请检查服务状态')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-shell">
      <section className="login-panel">
        <div className="brand-mark" aria-hidden="true"><span /><span /><span /></div>
        <h1>需求预测与库存控制系统</h1>
        <p>企业库存分析、补货与采购计划平台</p>
        <Form layout="vertical" onFinish={submit} requiredMark={false} size="large">
          <Form.Item label="账号" name="username" rules={[{ required: true, message: '请输入账号' }]}>
            <Input prefix={<UserOutlined />} autoComplete="username" placeholder="请输入账号" />
          </Form.Item>
          <Form.Item label="密码" name="password" rules={[{ required: true, message: '请输入密码' }]}>
            <Input.Password prefix={<LockOutlined />} autoComplete="current-password" placeholder="请输入密码" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading}>登录系统</Button>
        </Form>
      </section>
    </main>
  )
}
