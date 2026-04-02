import { useState } from 'react'
import { Layout, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { BrowserRouter } from 'react-router-dom'
import AppRoutes from './router'
import AppSidebar from './components/common/Sidebar'
import { themeConfig } from './theme'
import './index.css'

const { Content } = Layout

export default function App() {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <ConfigProvider locale={zhCN} theme={themeConfig}>
      <BrowserRouter>
        <Layout style={{ minHeight: '100vh' }}>
          <Layout.Sider
            collapsible
            collapsed={collapsed}
            onCollapse={setCollapsed}
            width={240}
            theme="dark"
            style={{ position: 'fixed', left: 0, top: 0, bottom: 0, overflow: 'auto', zIndex: 100 }}
          >
            <AppSidebar collapsed={collapsed} />
          </Layout.Sider>
          <Layout style={{ marginLeft: collapsed ? 80 : 240, transition: 'margin-left 0.2s' }}>
            <Content style={{ margin: 16, minHeight: 280 }}>
              <AppRoutes />
            </Content>
          </Layout>
        </Layout>
      </BrowserRouter>
    </ConfigProvider>
  )
}
