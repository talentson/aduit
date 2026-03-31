import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios'
import { message } from 'antd'

const getBaseURL = () => {
  if (import.meta.env.VITE_API_BASE_URL && import.meta.env.VITE_API_BASE_URL !== '') {
    return `${import.meta.env.VITE_API_BASE_URL}/api/v1`
  }
  return '/api/v1'
}

const api: AxiosInstance = axios.create({
  baseURL: getBaseURL(),
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const authStorage = localStorage.getItem('auth-storage')
    if (authStorage) {
      try {
        const authData = JSON.parse(authStorage)
        const token = authData?.state?.token
        if (token) {
          config.headers.Authorization = `Bearer ${token}`
        }
      } catch (e) {
        console.error('解析auth-storage失败:', e)
      }
    }
    return config
  },
  (error: AxiosError) => {
    return Promise.reject(error)
  }
)

api.interceptors.response.use(
  (response) => {
    return response
  },
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('auth-storage')
      window.location.href = '/login'
      message.error('登录已过期，请重新登录')
    } else if (error.response?.status === 500) {
      message.error('服务器内部错误，请联系管理员')
    } else if (error.code === 'ECONNABORTED') {
      message.error('请求超时，请稍后重试')
    } else if (!error.response) {
      message.error('网络连接失败，请检查网络')
    }
    return Promise.reject(error)
  }
)

export default api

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

export const knowledgeAPI = {
  search: (query: string, limit?: number) =>
    api.get('/knowledge/search', { params: { query, limit } }),

  getList: (params?: { category?: string; limit?: number; offset?: number }) =>
    api.get('/knowledge/list', { params }),

  getById: (id: string) => api.get(`/knowledge/${id}`),

  create: (data: { title: string; content: string; category: string; tags: string[] }) =>
    api.post('/knowledge', data),

  update: (id: string, data: Partial<{ title: string; content: string; category: string; tags: string[] }>) =>
    api.put(`/knowledge/${id}`, data),

  delete: (id: string) => api.delete(`/knowledge/${id}`),
}

export const auditAPI = {
  getProjects: () => api.get('/audit/projects'),

  getProject: (id: string) => api.get(`/audit/projects/${id}`),

  createProject: (data: { name: string; description?: string; fiscalYear: number; leadAuditor: string; teamMembers: string }) =>
    api.post('/audit/projects', data),

  analyze: (projectId: string, documents: File[]) => {
    const formData = new FormData()
    documents.forEach((doc) => formData.append('files', doc))
    return api.post(`/audit/projects/${projectId}/analyze`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  getIssues: (projectId: string) => api.get(`/audit/projects/${projectId}/issues`),

  updateIssue: (issueId: string, data: Partial<{ status: string; notes: string }>) =>
    api.put(`/audit/issues/${issueId}`, data),

  generateNotification: (projectId: string) =>
    api.post(`/audit/projects/${projectId}/generate-notification`),

  generatePlan: (projectId: string) =>
    api.post(`/audit/projects/${projectId}/generate-plan`),
}

export const documentAPI = {
  upload: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/document/parse', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  list: (params?: { type?: string; limit?: number }) =>
    api.get('/document/list', { params }),

  getContent: (id: string) => api.get(`/document/${id}/content`),

  preview: (id: string) => api.get(`/document/${id}/preview`),

  download: (id: string) => {
    const baseURL = import.meta.env.VITE_API_BASE_URL || ''
    const url = `${baseURL}/api/v1/document/${id}/download`
    // 创建一个隐藏的a元素来触发下载
    const link = document.createElement('a')
    link.href = url
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    return Promise.resolve({ success: true })
  },

  delete: (id: string) => api.delete(`/document/${id}`),

  generateReport: (data: { template: string; project_id: string }) =>
    api.post('/document/generate', data),
}

export const bankFlowAPI = {
  upload: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/bank-flow/import', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  analyze: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/bank-flow/analyze', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  getSuspicious: () => api.get('/bank-flow/analyze/suspicious'),

  getPatterns: () => api.get('/bank-flow/analyze/patterns'),

  getAnomalies: (method?: string) => api.get('/bank-flow/analyze/anomalies', { params: { method } }),

  getVisualization: () => api.get('/bank-flow/visualization'),

  getStats: () => api.get('/bank-flow/stats'),
}

export const aiAPI = {
  chat: (query: string, context?: { audit_id?: string; knowledge_id?: string }) =>
    api.post('/ai/chat', null, { params: { query, context } }),

  analyzeData: (data: Record<string, any>) => api.post('/ai/analyze', data),

  generateContent: (prompt: string, context?: Record<string, any>) =>
    api.post('/ai/generate', null, { params: { prompt, context } }),
}

export const forensicsAPI = {
  create: (data: { project_name: string; audit_target: string; audit_period: string; matters: string }) =>
    api.post('/forensics/', data),

  list: (params?: { project_name?: string; audit_target?: string; status?: string; page?: number; page_size?: number }) =>
    api.get('/forensics/', { params }),

  getById: (id: string) => api.get(`/forensics/${id}`),

  update: (id: string, data: Record<string, any>) => api.put(`/forensics/${id}`, data),

  delete: (id: string) => api.delete(`/forensics/${id}`),

  generateLegalProvisions: (id: string) => api.post(`/forensics/${id}/legal-provisions`),

  getAIAssistance: (id: string, query: string) => api.post(`/forensics/${id}/ai-assistance`, { query }),

  generateFromDocuments: (formData: FormData) => api.post('/forensics/from-documents', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
}

export const workingPaperAPI = {
  generateFromForensics: (forensicsId: string, template?: string) =>
    api.post('/working-paper/from-forensics', null, { params: { forensics_id: forensicsId, template } }),

  generateCustom: (data: Record<string, any>) => api.post('/working-paper/custom', data),

  getTemplates: () => api.get('/working-paper/templates'),

  list: (params?: { status?: string; template?: string; page?: number; page_size?: number }) =>
    api.get('/working-paper', { params }),

  getById: (id: string) => api.get(`/working-paper/${id}`),

  update: (id: string, data: Record<string, any>) => api.put(`/working-paper/${id}`, data),

  delete: (id: string) => api.delete(`/working-paper/${id}`),
}

export const dataCollectionAPI = {
  collect: (data: { audit_id: string; project_name: string; audit_target: string; audit_period: string; issues: string[] }) =>
    api.post('/data-collection/collect', data),

  getStatistics: () => api.get('/data-collection/statistics'),
}

export const knowledgeGraphAPI = {
  getGraph: () => api.get('/graph'),
  
  getNode: (nodeId: string) => api.get(`/graph/nodes/${nodeId}`),
  
  createNode: (data: Record<string, any>) => api.post('/graph/nodes', data),
  
  updateNode: (nodeId: string, data: Record<string, any>) => api.put(`/graph/nodes/${nodeId}`, data),
  
  deleteNode: (nodeId: string) => api.delete(`/graph/nodes/${nodeId}`),
  
  searchNodes: (keyword: string) => api.get('/graph/search', { params: { keyword } }),
  
  getStats: () => api.get('/graph/stats'),
}

export const settingsAPI = {
  // 获取个人资料
  getProfile: () => api.get('/settings/profile'),

  // 更新个人资料
  updateProfile: (data: { email?: string; full_name?: string; phone?: string }) =>
    api.put('/settings/profile', data),

  // 修改密码
  changePassword: (oldPassword: string, newPassword: string) =>
    api.post('/settings/change-password', { old_password: oldPassword, new_password: newPassword }),

  // 获取通知设置
  getNotificationSettings: () => api.get('/settings/notifications'),

  // 更新通知设置
  updateNotificationSettings: (data: { audit_issue_alert?: boolean; system_update_alert?: boolean; email_notification?: boolean }) =>
    api.put('/settings/notifications', data),

  // 获取系统设置
  getSystemSettings: () => api.get('/settings/system'),

  // 更新系统设置
  updateSystemSettings: (data: { language?: string; timezone?: string; page_size?: number; default_ai_model?: string; similarity_threshold?: number }) =>
    api.put('/settings/system', data),
}