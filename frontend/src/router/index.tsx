import { lazy, Suspense, type ComponentType } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { Spin } from 'antd'
import { ROUTES } from '../lib/routes'
import { useAuthStore } from '../stores/auth'

const Lazy = (importFn: () => Promise<{ default: ComponentType }>) => {
  const Component = lazy(importFn)
  return () => (
    <Suspense fallback={<Spin size="large" style={{ display: 'block', margin: '120px auto' }} />}>
      <Component />
    </Suspense>
  )
}

const Dashboard = Lazy(() => import('../modules/dashboard/pages/Dashboard'))
const AuditProjects = Lazy(() => import('../modules/audit/pages/Projects'))
const WorkingPaper = Lazy(() => import('../modules/audit/pages/WorkingPaper'))
const Forensics = Lazy(() => import('../modules/audit/pages/Forensics'))
const DataCollection = Lazy(() => import('../modules/audit/pages/DataCollection'))
const SyncStatus = Lazy(() => import('../modules/audit/pages/SyncStatus'))
const Compliance = Lazy(() => import('../modules/bid-review/pages/Compliance'))
const Collusion = Lazy(() => import('../modules/bid-review/pages/Collusion'))
const FullReview = Lazy(() => import('../modules/bid-review/pages/FullReview'))
const BidReports = Lazy(() => import('../modules/bid-review/pages/Reports'))
const KnowledgeBase = Lazy(() => import('../modules/knowledge/pages/KnowledgeBase'))
const KnowledgeGraph = Lazy(() => import('../modules/knowledge/pages/KnowledgeGraph'))
const Documents = Lazy(() => import('../modules/documents/pages/Documents'))
const DataSync = Lazy(() => import('../modules/data-sync/pages/DataSync'))
const BankFlow = Lazy(() => import('../modules/bank-flow/pages/BankFlow'))
const AIAssistant = Lazy(() => import('../modules/ai-assistant/pages/AIAssistant'))
const Settings = Lazy(() => import('../modules/settings/pages/Settings'))

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuthStore()
  if (!isAuthenticated) {
    return <Navigate to={ROUTES.LOGIN} replace />
  }
  return <>{children}</>
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route path={ROUTES.LOGIN} element={Lazy(() => import('../modules/auth/pages/Login'))()} />

      <Route
        path="/*"
        element={
          <ProtectedRoute>
            <Routes>
              <Route path={ROUTES.DASHBOARD.replace('/', '')} element={<Dashboard />} />

              <Route path={ROUTES.AUDIT_PROJECTS.replace('/', '')} element={<AuditProjects />} />
              <Route path={ROUTES.AUDIT_WORKING_PAPER.replace('/', '')} element={<WorkingPaper />} />
              <Route path={ROUTES.AUDIT_FORENSICS.replace('/', '')} element={<Forensics />} />
              <Route path={ROUTES.AUDIT_DATA_COLLECTION.replace('/', '')} element={<DataCollection />} />
              <Route path={ROUTES.AUDIT_SYNC_STATUS.replace('/', '')} element={<SyncStatus />} />

              <Route path={ROUTES.BID_REVIEW_COMPLIANCE.replace('/', '')} element={<Compliance />} />
              <Route path={ROUTES.BID_REVIEW_COLLUSION.replace('/', '')} element={<Collusion />} />
              <Route path={ROUTES.BID_REVIEW_FULL.replace('/', '')} element={<FullReview />} />
              <Route path={ROUTES.BID_REVIEW_REPORTS.replace('/', '')} element={<BidReports />} />

              <Route path={ROUTES.KNOWLEDGE_BASE.replace('/', '')} element={<KnowledgeBase />} />
              <Route path={ROUTES.KNOWLEDGE_GRAPH.replace('/', '')} element={<KnowledgeGraph />} />

              <Route path={ROUTES.DOCUMENTS.replace('/', '')} element={<Documents />} />
              <Route path={ROUTES.DATA_SYNC.replace('/', '')} element={<DataSync />} />
              <Route path={ROUTES.BANK_FLOW.replace('/', '')} element={<BankFlow />} />
              <Route path={ROUTES.AI_ASSISTANT.replace('/', '')} element={<AIAssistant />} />
              <Route path={ROUTES.SETTINGS.replace('/', '')} element={<Settings />} />

              <Route path="*" element={<Navigate to={ROUTES.DASHBOARD} replace />} />
            </Routes>
          </ProtectedRoute>
        }
      />
    </Routes>
  )
}
