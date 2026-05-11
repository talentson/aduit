import api from './client'

export const settingsAPI = {
  getProfile: () => api.get('/settings/profile'),
  updateProfile: (data: { email?: string; full_name?: string; phone?: string }) =>
    api.put('/settings/profile', data),
  changePassword: (oldPassword: string, newPassword: string) =>
    api.post('/settings/change-password', { old_password: oldPassword, new_password: newPassword }),
  getNotificationSettings: () => api.get('/settings/notifications'),
  updateNotificationSettings: (data: Record<string, any>) =>
    api.put('/settings/notifications', data),
  getSystemSettings: () => api.get('/settings/system'),
  updateSystemSettings: (data: Record<string, any>) =>
    api.put('/settings/system', data),
}
