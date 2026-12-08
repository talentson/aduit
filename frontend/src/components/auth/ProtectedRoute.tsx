import { type ReactNode, useState, useEffect } from 'react'
import { Navigate } from 'react-router-dom'
import { Spin } from 'antd'
import { useAuthStore, isTokenExpired } from '../../stores/auth'
import { ROUTES, DEFAULT_LANDING } from '../../lib/routes'

function useHydrated() {
  const [hydrated, setHydrated] = useState(() => useAuthStore.persist.hasHydrated())

  useEffect(() => {
    if (hydrated) return
    const unsub = useAuthStore.persist.onFinishHydration(() => {
      setHydrated(true)
    })
    if (useAuthStore.persist.hasHydrated()) {
      setHydrated(true)
    }
    return unsub
  }, [])

  return hydrated
}

/**
 * 受保护路由守卫：仅允许已登录且 token 未过期的用户访问
 * - 未登录或 token 已过期 → 重定向到登录页
 */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const tokenExpiresAt = useAuthStore((s) => s.tokenExpiresAt)
  const hydrated = useHydrated()

  if (!hydrated) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh' }}>
        <Spin size="large" tip="加载中..." />
      </div>
    )
  }

  if (!isAuthenticated || isTokenExpired(tokenExpiresAt)) {
    return <Navigate to={ROUTES.LOGIN} replace />
  }
  return <>{children}</>
}

/**
 * 访客路由守卫：仅允许未登录或 token 已过期的用户访问（如登录页）
 * - 已登录且 token 有效 → 重定向到默认落地页
 */
export function GuestRoute({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const tokenExpiresAt = useAuthStore((s) => s.tokenExpiresAt)
  const hydrated = useHydrated()

  if (!hydrated) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh' }}>
        <Spin size="large" tip="加载中..." />
      </div>
    )
  }

  if (isAuthenticated && !isTokenExpired(tokenExpiresAt)) {
    return <Navigate to={DEFAULT_LANDING} replace />
  }
  return <>{children}</>
}