import { BrowserRouter } from 'react-router-dom'
import { useGlobalSearchHotkey } from './components/common/GlobalSearch'
import RouteProgress from './components/common/RouteProgress'
import ErrorBoundary from './components/common/ErrorBoundary'
import AppRoutes from './router'

function AppContent() {
  useGlobalSearchHotkey()
  return (
    <>
      <RouteProgress />
      <AppRoutes />
    </>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <AppContent />
      </BrowserRouter>
    </ErrorBoundary>
  )
}