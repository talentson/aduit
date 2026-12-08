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

// R151+: 所有页面组件懒加载注册
const Dashboard = Lazy(() => import('../modules/dashboard/pages/Dashboard'))
const Projects = Lazy(() => import('../modules/audit/pages/Projects'))
const Workbench = Lazy(() => import('../modules/audit/pages/Workbench'))
const KnowledgeBase = Lazy(() => import('../modules/knowledge/pages/KnowledgeBase'))
const KnowledgeGraph = Lazy(() => import('../modules/knowledge/pages/KnowledgeGraph'))
const Documents = Lazy(() => import('../modules/documents/pages/Documents'))
const Settings = Lazy(() => import('../modules/settings/pages/Settings'))
const Analysis = Lazy(() => import('../modules/ai-assistant/pages/AIAssistant'))
const Login = Lazy(() => import('../modules/auth/pages/Login'))
const Register = Lazy(() => import('../modules/auth/pages/Register'))
// R151+: 新增路由对应的页面组件
const Forensics = Lazy(() => import('../modules/audit/pages/Forensics'))
const WorkingPaper = Lazy(() => import('../modules/audit/pages/WorkingPaper'))
const SyncStatus = Lazy(() => import('../modules/audit/pages/SyncStatus'))
const DataCollection = Lazy(() => import('../modules/audit/pages/DataCollection'))
const BankFlow = Lazy(() => import('../modules/bank-flow/pages/BankFlow'))
const Collusion = Lazy(() => import('../modules/bid-review/pages/Collusion'))
const Compliance = Lazy(() => import('../modules/bid-review/pages/Compliance'))
const FullReview = Lazy(() => import('../modules/bid-review/pages/FullReview'))
const BidReports = Lazy(() => import('../modules/bid-review/pages/Reports'))
const Cases = Lazy(() => import('../modules/cases/pages/Cases'))
const Rules = Lazy(() => import('../modules/rules/pages/Rules'))
const DataSync = Lazy(() => import('../modules/data-sync/pages/DataSync'))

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
        path={ROUTES.REGISTER}
        element={
          <GuestRoute>
            <Register />
          </GuestRoute>
        }
      />

      <Route element={<ProtectedLayout />}>
        <Route path="/" element={<Navigate to={ROUTES.WORKBENCH} replace />} />
        <Route path={ROUTES.WORKBENCH} element={<Workbench />} />
        <Route path={`${ROUTES.WORKBENCH}/:projectId`} element={<Workbench />} />
        <Route path={ROUTES.DASHBOARD} element={<Dashboard />} />
        <Route path={ROUTES.PROJECTS} element={<Projects />} />
        {/* R151+: 新增路由 */}
        <Route path={ROUTES.FORENSICS} element={<Forensics />} />
        <Route path={ROUTES.WORKING_PAPER} element={<WorkingPaper />} />
        <Route path={ROUTES.SYNC_STATUS} element={<SyncStatus />} />
        <Route path={ROUTES.DATA_COLLECTION} element={<DataCollection />} />
        <Route path={ROUTES.KNOWLEDGE} element={<KnowledgeBase />} />
        <Route path={ROUTES.KNOWLEDGE_GRAPH} element={<KnowledgeGraph />} />
        <Route path={ROUTES.BANK_FLOW} element={<BankFlow />} />
        <Route path={ROUTES.BID_COLLUSION} element={<Collusion />} />
        <Route path={ROUTES.BID_COMPLIANCE} element={<Compliance />} />
        <Route path={ROUTES.BID_FULL_REVIEW} element={<FullReview />} />
        <Route path={ROUTES.BID_REPORTS} element={<BidReports />} />
        <Route path={ROUTES.CASES} element={<Cases />} />
        <Route path={ROUTES.RULES} element={<Rules />} />
        <Route path={ROUTES.DOCUMENTS} element={<Documents />} />
        <Route path={ROUTES.DATA_SYNC} element={<DataSync />} />
        <Route path={ROUTES.SETTINGS} element={<Settings />} />
        <Route path={ROUTES.ANALYSIS} element={<Analysis />} />
        <Route path="*" element={<Navigate to={ROUTES.DASHBOARD} replace />} />
      </Route>
    </Routes>
  )
}