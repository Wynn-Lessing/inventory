import {
  AppstoreOutlined, BarChartOutlined, CloudUploadOutlined, DatabaseOutlined,
  ExportOutlined, FileSearchOutlined, HistoryOutlined, LineChartOutlined,
  SettingOutlined, ShoppingCartOutlined, SwapOutlined,
} from '@ant-design/icons'
import { Avatar, Button, Layout, Menu, Space, Typography } from 'antd'
import { useMemo, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

const { Sider, Content } = Layout

const navItems = [
  { key: '/', icon: <AppstoreOutlined />, label: '总览看板' },
  { key: '/summary', icon: <DatabaseOutlined />, label: '数据汇总' },
  { key: '/outbound', icon: <LineChartOutlined />, label: '出库分析' },
  { key: '/saleable', icon: <BarChartOutlined />, label: '可售天数分析' },
  { key: '/turnover', icon: <SwapOutlined />, label: '库存周转分析' },
  { key: '/reorder', icon: <ShoppingCartOutlined />, label: '补单分析' },
  { key: '/uploads', icon: <CloudUploadOutlined />, label: '数据上传' },
  { key: '/maintenance', icon: <FileSearchOutlined />, label: '数据维护' },
  { key: '/audit', icon: <HistoryOutlined />, label: '修改记录' },
  { key: '/exports', icon: <ExportOutlined />, label: '导出中心' },
  { key: '/parameters', icon: <SettingOutlined />, label: '参数配置' },
]

const titles = Object.fromEntries(navItems.map((item) => [item.key, item.label]))

export default function AppShell({ children, onLogout }: { children: ReactNode; onLogout: () => void }) {
  const navigate = useNavigate()
  const location = useLocation()
  const selectedKey = useMemo(() => navItems.find((item) => item.key !== '/' && location.pathname.startsWith(item.key))?.key || '/', [location.pathname])
  const user = JSON.parse(localStorage.getItem('inventory-auth-user') || '{}')

  return (
    <Layout className="app-layout">
      <Sider width={224} className="app-sider" breakpoint="lg" collapsedWidth={72}>
        <div className="app-brand">
          <div className="brand-mark small" aria-hidden="true"><span /><span /><span /></div>
          <strong>需求预测与<br />库存控制系统</strong>
        </div>
        <Menu mode="inline" selectedKeys={[selectedKey]} items={navItems} onClick={({ key }) => navigate(key)} />
        <div className="sider-footer">
          <Space>
            <Avatar size={30}>{(user.display_name || '管').slice(0, 1)}</Avatar>
            <span className="user-name">{user.display_name || '系统用户'}</span>
          </Space>
          <Button type="text" size="small" onClick={onLogout}>退出</Button>
        </div>
      </Sider>
      <Layout>
        <header className="app-header">
          <Typography.Title level={3}>{titles[selectedKey]}</Typography.Title>
          <span className="header-subtitle">规则版本 V1.0</span>
        </header>
        <Content className="app-content">{children}</Content>
      </Layout>
    </Layout>
  )
}

