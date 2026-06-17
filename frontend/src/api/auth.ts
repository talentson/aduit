import api from './client'
import type { LoginRequest, LoginResponse, RegisterRequest, User } from '../types'

export const authAPI = {
  login: (data: LoginRequest) =>
    api.post<LoginResponse>('/auth/login', data),

  register: (data: RegisterRequest) =>
    api.post<{ message: string; user_id: string }>('/auth/register', data),

  refresh: (refreshToken: string) =>
    api.post<{ access_token: string }>('/auth/refresh', { refresh_token: refreshToken }),

  getCurrentUser: () =>
    api.get<User>('/auth/me'),

  /** 设置双因素认证 — 对应 POST /auth/mfa/setup */
  setupMFA: () =>
    api.post<{ secret: string; qr_code_url: string }>('/auth/mfa/setup'),

  /** 启用双因素认证 — 对应 POST /auth/mfa/enable */
  enableMFA: (token: string) =>
    api.post<{ message: string }>('/auth/mfa/enable', { token }),

  /** 禁用双因素认证 — 对应 POST /auth/mfa/disable */
  disableMFA: (password: string) =>
    api.post<{ message: string }>('/auth/mfa/disable', { password }),
}
