import api from './client'
import type { User, NotificationSettings, UpdateNotificationSettingsRequest, SystemSettings, UpdateSystemSettingsRequest } from '../types'

export const settingsAPI = {
  updateProfile: (data: { email?: string; full_name?: string; phone?: string }, opts?: { signal?: AbortSignal }) =>
    api.put<User>('/auth/profile', data, opts?.signal ? { signal: opts.signal } : {}),

  changePassword: (currentPassword: string, newPassword: string, opts?: { signal?: AbortSignal }) =>
    api.post<{ message: string }>('/auth/change-password', { current_password: currentPassword, new_password: newPassword }, opts?.signal ? { signal: opts.signal } : {}),

  getNotificationSettings: (opts?: { signal?: AbortSignal }) =>
    api.get<NotificationSettings>('/settings/notifications', opts),

  updateNotificationSettings: (data: UpdateNotificationSettingsRequest, opts?: { signal?: AbortSignal }) =>
    api.put<NotificationSettings>('/settings/notifications', data, opts?.signal ? { signal: opts.signal } : {}),

  getSystemSettings: (opts?: { signal?: AbortSignal }) =>
    api.get<SystemSettings>('/settings/system', opts),

  updateSystemSettings: (data: UpdateSystemSettingsRequest, opts?: { signal?: AbortSignal }) =>
    api.put<SystemSettings>('/settings/system', data, opts?.signal ? { signal: opts.signal } : {}),
}
