import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { User } from '../types'

// 缓存版本号：修改后旧格式缓存将被自动清除
const AUTH_STORAGE_VERSION = 2

interface AuthState {
  user: User | null
  token: string | null
  refreshToken: string | null
  tokenExpiresAt: number | null
  isAuthenticated: boolean
  login: (token: string, refreshToken: string, user: User, expiresIn?: number) => void
  refreshTokenSuccess: (token: string, expiresIn?: number) => void
  logout: () => void
  setUser: (user: User) => void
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

      logout: () => {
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
      // 版本升级时自动清除旧格式缓存
      migrate: (persistedState: any, version: number) => {
        if (version < AUTH_STORAGE_VERSION) {
          // 旧版本缓存格式不兼容，返回初始空状态
          return null
        }
        return persistedState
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