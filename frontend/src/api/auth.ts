import api from './client'
import type { LoginRequest, LoginResponse, LoginSuccessResponse, RegisterRequest, User } from '../types'

export const authAPI = {
  login: (data: LoginRequest) =>
    api.post<LoginResponse>('/auth/login', data),

  register: (data: RegisterRequest) =>
    api.post<{ message: string; user_id: string }>('/auth/register', data),

  refresh: (refreshToken: string) =>
    api.post<{ access_token: string }>('/auth/refresh', { refresh_token: refreshToken }),

  logout: () =>
    api.post<{ message: string }>('/auth/logout'),

  getCurrentUser: () =>
    api.get<User>('/auth/me'),

  changePassword: (data: { current_password: string; new_password: string }) =>
    api.post<{ message: string }>('/auth/change-password', data),

  updateProfile: (data: { email?: string; username?: string }) =>
    api.put<{ message: string; user: User }>('/auth/profile', data),

  setupMFA: () =>
    // provisioning_uri 为 otpauth://totp/... 原文，应直接用于本地渲染二维码。
    // qr_code_url 已废弃：后端曾把它指向第三方二维码服务 URL，
    // 其内容会被编码进二维码，导致验证器无法绑定且有密钥外泄风险。
    api.post<{ secret: string; provisioning_uri: string; qr_code_url?: string }>('/auth/mfa/setup'),

  enableMFA: (code: string) =>
    api.post<{ message: string; mfa_enabled: boolean }>('/auth/mfa/enable', { code }),

  disableMFA: (current_password: string) =>
    api.post<{ message: string; mfa_enabled: boolean }>('/auth/mfa/disable', { current_password }),

  verifyMFA: (data: { mfa_token: string; code: string }) =>
    api.post<LoginSuccessResponse>('/auth/mfa/verify', data),
}
