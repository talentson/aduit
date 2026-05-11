import api from './client'

export const authAPI = {
  login: (username: string, password: string) =>
    api.post('/auth/login', { username, password }),
  register: (data: { username: string; email: string; password: string }) =>
    api.post('/auth/register', data),
  logout: () => api.post('/auth/logout'),
  getCurrentUser: () => api.get('/auth/me'),
  changePassword: (oldPassword: string, newPassword: string) =>
    api.post('/auth/change-password', { old_password: oldPassword, new_password: newPassword }),
  setupMFA: () => api.post('/auth/mfa/setup'),
  enableMFA: (token: string) => api.post('/auth/mfa/enable', { token }),
  disableMFA: (password: string) => api.post('/auth/mfa/disable', { password }),
}
