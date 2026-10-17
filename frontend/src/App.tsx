import { useEffect } from 'react'
import { BrowserRouter, useNavigate } from 'react-router-dom'
import RouteProgress from './components/common/RouteProgress'
import ErrorBoundary from './components/common/ErrorBoundary'
import AppRoutes from './router'
import { useUpdateCheck } from './hooks/useUpdateCheck'
import FeedbackButton from './components/FeedbackButton'
import NPSSurvey from './components/NPSSurvey'
import { useNPSSurvey } from './hooks/useNPSSurvey'
import { AUTH_REQUIRED_EVENT } from './api/client'
import { ROUTES } from './lib/routes'

function AppContent() {
  const navigate = useNavigate()
  useUpdateCheck()
  const nps = useNPSSurvey()

  useEffect(() => {
    const handleAuthRequired = () => {
      navigate(ROUTES.LOGIN, { replace: true })
    }
    window.addEventListener(AUTH_REQUIRED_EVENT, handleAuthRequired)
    return () => window.removeEventListener(AUTH_REQUIRED_EVENT, handleAuthRequired)
  }, [navigate])

  return (
    <>
      <RouteProgress />
      <AppRoutes />
      <FeedbackButton />
      <NPSSurvey visible={nps.visible} onClose={nps.hideSurvey} />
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