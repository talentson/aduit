import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { User } from '../types'
import { authAPI } from '../api/auth'

const AUTH_STORAGE_VERSION = 2

interface AuthState {
  user: User | null
  token: string | null
  refreshToken: string | null
  tokenExpiresAt: number | null
  isAuthenticated: boolean
  login: (token: string, refreshToken: string, user: User, expiresIn?: number) => void
  refreshTokenSuccess: (token: string, expiresIn?: number) => void
  logout: () => Promise<void>
  setUser: (user: User) => void
}

interface PersistedAuthState {
  state?: Partial<AuthState>
  version?: number
}

function isTokenExpired(expiresAt: number | null): boolean {
  if (!expiresAt) return true
  return Date.now() >= expiresAt
}

// 阈值改为 300 秒（5分钟），提前刷新 token 避免请求时 token 已过期
function isAboutToExpire(expiresAt: number | null): boolean {
  if (!expiresAt) return true
  return Date.now() + 300000 >= expiresAt
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, _get) => ({
      user: null,
      token: null,
      refreshToken: null,
      tokenExpiresAt: null,
      isAuthenticated: false,

      // expiresIn 默认 1800 秒（30分钟），与后端 access_token_expire_minutes=30 一致
      login: (token, refreshToken, user, expiresIn = 1800) =>
        set({
          token,
          refreshToken,
          user,
          tokenExpiresAt: Date.now() + expiresIn * 1000,
          isAuthenticated: true,
        }),

      // expiresIn 默认 1800 秒（30分钟），与后端 access_token_expire_minutes=30 一致
      refreshTokenSuccess: (token, expiresIn = 1800) =>
        set((_state) => ({
          token,
          tokenExpiresAt: Date.now() + expiresIn * 1000,
          isAuthenticated: true,
        })),

      logout: async () => {
        try {
          await authAPI.logout()
        } catch {
          // 有意吞掉: 服务端吊销 token 失败(如已过期/网络中断)时，
          // 本地凭据仍必须清除 —— 否则用户会停留在一个无法通过服务端校验的
          // "已登录" 状态。这不是遗漏，而是登出流程的必要分支。
        }
        useAuthStore.persist.clearStorage()
        set({
          user: null,
          token: null,
          refreshToken: null,
          tokenExpiresAt: null,
          isAuthenticated: false,
        })
      },

      setUser: (user) => set({ user }),
    }),
    {
      name: 'audit-v6-auth',
      version: AUTH_STORAGE_VERSION,
      migrate: (persistedState: unknown, version: number) => {
        if (version < AUTH_STORAGE_VERSION) {
          return null
        }
        return persistedState as PersistedAuthState
      },
      onRehydrateStorage: () => (state) => {
        if (state && isTokenExpired(state.tokenExpiresAt)) {
          state.user = null
          state.token = null
          state.refreshToken = null
          state.tokenExpiresAt = null
          state.isAuthenticated = false
        }
      },
    }
  )
)

// R35: 计算选择器(避免组件内重复算)
export const authSelectors = {
  /** 当前是否已登录(且 token 未过期) */
  isLoggedIn: (s: AuthState) => s.isAuthenticated && !isTokenExpired(s.tokenExpiresAt),
  /** token 是否即将过期(< 5min) */
  willExpireSoon: (s: AuthState) => isAboutToExpire(s.tokenExpiresAt),
  /** 是否已过期 */
  isExpired: (s: AuthState) => isTokenExpired(s.tokenExpiresAt),
  /** 当前用户 ID(无则返回 null) */
  userId: (s: AuthState) => s.user?.id ?? null,
  /** 当前用户角色 */
  userRole: (s: AuthState) => s.user?.role ?? 'user',
}

export { isTokenExpired, isAboutToExpire }