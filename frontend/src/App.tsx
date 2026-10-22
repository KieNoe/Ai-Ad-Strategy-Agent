import { Avatar, Dropdown, Layout, Menu, Space } from 'antd'
import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import History from './pages/History'
import Knowledge from './pages/Knowledge'
import Login from './pages/Login'
import Register from './pages/Register'
import RequireAuth from './components/RequireAuth'
import StrategyGenerate from './pages/StrategyGenerate'
import { useAuthStore } from './store/useAuthStore'

const { Header, Content } = Layout

/** 路由与顶部菜单映射 */
const NAV_ITEMS: { key: string; label: string; path: string }[] = [
  { key: '/', label: '策略生成', path: '/' },
  { key: '/history', label: '历史记录', path: '/history' },
  { key: '/knowledge', label: '知识库', path: '/knowledge' },
]

/** 整体布局：顶部导航 + 用户菜单 + 内容区（受保护页面共用） */
function AppLayout() {
  const location = useLocation()
  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  const selectedKey =
    NAV_ITEMS.find((item) => item.key === location.pathname)?.key ?? '/'

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 24,
          paddingInline: 24,
        }}
      >
        <Link
          to="/"
          style={{ color: '#fff', fontSize: 16, fontWeight: 600, whiteSpace: 'nowrap' }}
        >
          智能广告投放策略 Agent
        </Link>
        <Menu
          theme="dark"
          mode="horizontal"
          selectedKeys={[selectedKey]}
          items={NAV_ITEMS.map((item) => ({
            key: item.key,
            label: <Link to={item.path}>{item.label}</Link>,
          }))}
          style={{ flex: 1, minWidth: 0 }}
        />
        <Dropdown
          menu={{
            items: [
              {
                key: 'logout',
                label: '退出登录',
                onClick: () => logout(),
              },
            ],
          }}
          placement="bottomRight"
        >
          <Space size="small" style={{ cursor: 'pointer', color: '#fff' }}>
            <Avatar size="small">{(user?.username ?? '?').slice(0, 1).toUpperCase()}</Avatar>
            <span>{user?.username ?? '未登录'}</span>
          </Space>
        </Dropdown>
      </Header>
      <Content style={{ padding: 24 }}>
        <Outlet />
      </Content>
    </Layout>
  )
}

/** 应用根组件：登录/注册独立路由，其余页面经 RequireAuth 守卫 + AppLayout */
function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route path="/" element={<StrategyGenerate />} />
          <Route path="/history" element={<History />} />
          <Route path="/knowledge" element={<Knowledge />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
