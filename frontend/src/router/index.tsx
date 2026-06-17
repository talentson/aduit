import { lazy, Suspense, type ComponentType } from 'react'
import { Layout } from 'antd'
import { Routes, Route, Navigate, Outlet } from 'react-router-dom'
import { PageLoading } from '../components/common/PageLoading'
import ErrorBoundary from '../components/common/ErrorBoundary'
import { ProtectedRoute, GuestRoute } from '../components/auth/ProtectedRoute'
import AppSidebar from '../components/common/Sidebar'
import GlobalSearch, { useGlobalSearchHotkey } from '../components/common/GlobalSearch'
import { ROUTES } from '../lib/routes'
import { usePreferencesStore } from '../stores/preferences'

const { Content } = Layout

const Lazy = (importFn: () => Promise<{ default: ComponentType }>) => {
  const Component = lazy(importFn)
  return () => (
    <ErrorBoundary>
      <Suspense fallback={<PageLoading />}>
        <Component />
      </Suspense>
    </ErrorBoundary>
  )
}

const Dashboard = Lazy(() => import('../modules/dashboard/pages/Dashboard'))
const Projects = Lazy(() => import('../modules/audit/pages/Projects'))
const KnowledgeBase = Lazy(() => import('../modules/knowledge/pages/KnowledgeBase'))
const Documents = Lazy(() => import('../modules/documents/pages/Documents'))
const Settings = Lazy(() => import('../modules/settings/pages/Settings'))
const Analysis = Lazy(() => import('../modules/ai-assistant/pages/AIAssistant'))
const Login = Lazy(() => import('../modules/auth/pages/Login'))
const Register = Lazy(() => import('../modules/auth/pages/Register'))

function ProtectedLayout() {
  const sidebarState = usePreferencesStore((s) => s.sidebarState)
  const setSidebarState = usePreferencesStore((s) => s.setSidebarState)
  const collapsed = sidebarState === 'collapsed'
  const setCollapsed = (collapsed: boolean) => setSidebarState(collapsed ? 'collapsed' : 'expanded')
  const { open, close } = useGlobalSearchHotkey()

  return (
    <ProtectedRoute>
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
            <Outlet />
          </Content>
        </Layout>
        <GlobalSearch open={open} onClose={close} />
      </Layout>
    </ProtectedRoute>
  )
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route
        path={ROUTES.LOGIN}
        element={
          <GuestRoute>
            <Login />
          </GuestRoute>
        }
      />
      <Route
        path="/register"
        element={
          <GuestRoute>
            <Register />
          </GuestRoute>
        }
      />

      <Route element={<ProtectedLayout />}>
        <Route path={ROUTES.DASHBOARD} element={<Dashboard />} />
        <Route path={ROUTES.PROJECTS} element={<Projects />} />
        <Route path={ROUTES.KNOWLEDGE} element={<KnowledgeBase />} />
        <Route path={ROUTES.DOCUMENTS} element={<Documents />} />
        <Route path={ROUTES.SETTINGS} element={<Settings />} />
        <Route path={ROUTES.ANALYSIS} element={<Analysis />} />
        <Route path="*" element={<Navigate to={ROUTES.DASHBOARD} replace />} />
      </Route>
    </Routes>
  )
}