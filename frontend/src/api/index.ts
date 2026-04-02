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

export const auditAPI = {
  getProjects: () => api.get('/audit/projects'),
  getProject: (id: string) => api.get(`/audit/projects/${id}`),
  createProject: (data: Record<string, any>) => api.post('/audit/projects', data),
  analyze: (projectId: string, documents: File[]) => {
    const formData = new FormData()
    documents.forEach((doc) => formData.append('files', doc))
    return api.post(`/audit/projects/${projectId}/analyze`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  getIssues: (projectId: string) => api.get(`/audit/projects/${projectId}/issues`),
  updateIssue: (issueId: string, data: Record<string, any>) =>
    api.put(`/audit/issues/${issueId}`, data),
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
    return api.post('/bank-flow/Analyze', formData, {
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
  chat: (query: string, context?: Record<string, any>) =>
    api.post('/ai/chat', null, { params: { query, context } }),
  analyzeData: (data: Record<string, any>) => api.post('/ai/analyze', data),
  generateContent: (prompt: string, context?: Record<string, any>) =>
    api.post('/ai/generate', null, { params: { prompt, context } }),
}

export const forensicsAPI = {
  create: (data: Record<string, any>) => api.post('/forensics/', data),
  list: (params?: Record<string, any>) => api.get('/forensics/', { params }),
  getById: (id: string) => api.get(`/forensics/${id}`),
  update: (id: string, data: Record<string, any>) => api.put(`/forensics/${id}`, data),
  delete: (id: string) => api.delete(`/forensics/${id}`),
  generateLegalProvisions: (id: string) => api.post(`/forensics/${id}/legal-provisions`),
  getAIAssistance: (id: string, query: string) => api.post(`/forensics/${id}/ai-assistance`, { query }),
}

export const workingPaperAPI = {
  generateFromForensics: (forensicsId: string, template?: string) =>
    api.post('/working-paper/from-forensics', null, { params: { forensics_id: forensicsId, template } }),
  generateCustom: (data: Record<string, any>) => api.post('/working-paper/custom', data),
  getTemplates: () => api.get('/working-paper/templates'),
  list: (params?: Record<string, any>) => api.get('/working-paper', { params }),
  getById: (id: string) => api.get(`/working-paper/${id}`),
  update: (id: string, data: Record<string, any>) => api.put(`/working-paper/${id}`, data),
  delete: (id: string) => api.delete(`/working-paper/${id}`),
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

export const syncAPI = {
  getImportTasks: () => api.get('/sync/import-tasks'),
  getExportTasks: () => api.get('/sync/export-tasks'),
  getStats: () => api.get('/sync/stats'),
  cancelTask: (taskId: string) => api.post(`/sync/tasks/${taskId}/cancel`),
  retryTask: (taskId: string) => api.post(`/sync/tasks/${taskId}/retry`),
}

export const projectSyncAPI = {
  getProjectSyncStatus: (projectId: string) => api.get(`/audit/projects/${projectId}/sync-status`),
  syncProject: (projectId: string) => api.post(`/audit/projects/${projectId}/sync`),
  getSyncLogs: (projectId: string) => api.get(`/audit/projects/${projectId}/sync-logs`),
}

export const dataCollectionAPI = {
  collect: (data: Record<string, any>) => api.post('/data-collection/collect', data),
  getStatistics: () => api.get('/data-collection/statistics'),
  list: (params?: Record<string, any>) => api.get('/data-collection', { params }),
  getById: (id: string) => api.get(`/data-collection/${id}`),
  cancel: (id: string) => api.post(`/data-collection/${id}/cancel`),
}

export const dashboardAPI = {
  getKPICards: () => api.get('/dashboard/kpi'),
  getIssuesDistribution: () => api.get('/dashboard/issues/distribution'),
  getMonthlyTrend: () => api.get('/dashboard/issues/trend'),
  getIssuesTable: (params?: { page?: number; page_size?: number }) =>
    api.get('/dashboard/issues', { params }),
  getSystemHealth: () => api.get('/dashboard/health'),
  getRealtimeMetrics: () => api.get('/dashboard/metrics'),
  getRecentActivities: (limit?: number) => api.get('/dashboard/activities', { params: { limit } }),
  exportData: (type: string, format: 'csv' | 'json') =>
    api.get(`/dashboard/export/${type}`, { params: { format } }),
}

export const bidReviewAPI = {
  // 符合性审查
  compliance: {
    list: (params?: Record<string, any>) => api.get('/bid-review/compliance', { params }),
    getById: (id: string) => api.get(`/bid-review/compliance/${id}`),
    create: (data: Record<string, any>) => api.post('/bid-review/compliance', data),
    update: (id: string, data: Record<string, any>) => api.put(`/bid-review/compliance/${id}`, data),
    delete: (id: string) => api.delete(`/bid-review/compliance/${id}`),
    runCheck: (projectId: string) => api.post(`/bid-review/compliance/${projectId}/run`),
    getResults: (projectId: string) => api.get(`/bid-review/compliance/${projectId}/results`),
  },
  // 串标检测
  collusion: {
    list: (params?: Record<string, any>) => api.get('/bid-review/collusion', { params }),
    getById: (id: string) => api.get(`/bid-review/collusion/${id}`),
    create: (data: Record<string, any>) => api.post('/bid-review/collusion', data),
    delete: (id: string) => api.delete(`/bid-review/collusion/${id}`),
    runDetection: (projectId: string) => api.post(`/bid-review/collusion/${projectId}/detect`),
    getResults: (projectId: string) => api.get(`/bid-review/collusion/${projectId}/results`),
    getSimilarityMatrix: (projectId: string) => api.get(`/bid-review/collusion/${projectId}/similarity`),
  },
  // 完整审查
  fullReview: {
    list: (params?: Record<string, any>) => api.get('/bid-review/full', { params }),
    getById: (id: string) => api.get(`/bid-review/full/${id}`),
    create: (data: Record<string, any>) => api.post('/bid-review/full', data),
    delete: (id: string) => api.delete(`/bid-review/full/${id}`),
    runFullReview: (projectId: string) => api.post(`/bid-review/full/${projectId}/run`),
    getResults: (projectId: string) => api.get(`/bid-review/full/${projectId}/results`),
    getReport: (id: string) => api.get(`/bid-review/full/${id}/report`),
  },
  // 报告管理
  reports: {
    list: (params?: Record<string, any>) => api.get('/bid-review/reports', { params }),
    getById: (id: string) => api.get(`/bid-review/reports/${id}`),
    create: (data: Record<string, any>) => api.post('/bid-review/reports', data),
    update: (id: string, data: Record<string, any>) => api.put(`/bid-review/reports/${id}`, data),
    delete: (id: string) => api.delete(`/bid-review/reports/${id}`),
    generate: (projectId: string, type: string) => api.post(`/bid-review/reports/${projectId}/generate`, { type }),
    download: (id: string) => api.get(`/bid-review/reports/${id}/download`, { responseType: 'blob' }),
  },
}
