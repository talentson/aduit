import { type ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuthStore, isTokenExpired } from '../../stores/auth'

/**
 * 受保护路由守卫：仅允许已登录且 token 未过期的用户访问
 * - 未登录或 token 已过期 → 重定向到登录页
 */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const tokenExpiresAt = useAuthStore((s) => s.tokenExpiresAt)

  // 必须同时满足：标记已登录 + token 未过期
  if (!isAuthenticated || isTokenExpired(tokenExpiresAt)) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}

/**
 * 访客路由守卫：仅允许未登录或 token 已过期的用户访问（如登录页）
 * - 已登录且 token 有效 → 重定向到仪表盘
 */
export function GuestRoute({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const tokenExpiresAt = useAuthStore((s) => s.tokenExpiresAt)

  // 已登录且 token 未过期 → 不允许访问登录页，重定向到仪表盘
  if (isAuthenticated && !isTokenExpired(tokenExpiresAt)) {
    return <Navigate to="/dashboard" replace />
  }
  return <>{children}</>
}