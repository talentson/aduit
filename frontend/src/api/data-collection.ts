import api from './client'

export const dataCollectionAPI = {
  collect: (data: Record<string, any>) => api.post('/data-collection/collect', data),
  getStatistics: () => api.get('/data-collection/statistics'),
  getCapabilities: () => api.get('/data-collection/capabilities'),

  createTask: (data: Record<string, any>) => api.post('/data-collection/tasks', data),
  getTaskProgress: (taskId: string) => api.post(`/data-collection/tasks/${taskId}/progress`, {}),
  getProjectItems: (projectId: string, params?: Record<string, any>) =>
    api.get(`/data-collection/projects/${projectId}/items`, { params }),

  uploadFile: (file: File, options?: { project_name?: string; industry_hint?: string; data_type_hint?: string }) => {
    const formData = new FormData()
    formData.append('file', file)
    if (options?.project_name) formData.append('project_name', options.project_name)
    if (options?.industry_hint) formData.append('industry_hint', options.industry_hint)
    if (options?.data_type_hint) formData.append('data_type_hint', options.data_type_hint)
    return api.post('/data-collection/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  batchUpload: (files: File[], options?: { project_name?: string; industry_hint?: string }) => {
    const formData = new FormData()
    files.forEach(f => formData.append('files', f))
    if (options?.project_name) formData.append('project_name', options.project_name)
    if (options?.industry_hint) formData.append('industry_hint', options.industry_hint)
    return api.post('/data-collection/batch-upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  listTables: () => api.get('/data-collection/tables'),
  getTablePreview: (tableName: string, limit = 50) =>
    api.get(`/data-collection/tables/${encodeURIComponent(tableName)}/preview`, { params: { limit } }),
  getTableProfile: (tableName: string) =>
    api.get(`/data-collection/tables/${encodeURIComponent(tableName)}/profile`),
  getTableProfileFast: (tableName: string) =>
    api.get(`/data-collection/tables/${encodeURIComponent(tableName)}/profile-fast`),
  getGlobalProfile: () => api.get('/data-collection/profile'),
  deleteTable: (tableName: string) =>
    api.delete(`/data-collection/tables/${encodeURIComponent(tableName)}`),
  cleanupTables: () => api.post('/data-collection/tables/cleanup', {}),
  checkDuplicates: (tableName: string, columns?: string[], limit = 100) =>
    api.post(`/data-collection/tables/${encodeURIComponent(tableName)}/duplicates`, { columns, limit }),
  getQuerySuggestions: (tableName: string) =>
    api.get(`/data-collection/tables/${encodeURIComponent(tableName)}/suggestions`),

  executeSQL: (sql: string, limit = 500) =>
    api.post('/data-collection/sql/execute', { sql, limit }),
  nl2sql: (question: string) => api.post('/data-collection/sql/nl2sql', { question }),
  aiAsk: (question: string, limit = 500) => api.post('/data-collection/sql/ask', { question, limit }),
  getSqlHistory: (limit = 50) => api.get('/data-collection/sql/history', { params: { limit } }),
  clearSqlHistory: () => api.delete('/data-collection/sql/history'),

  exportTable: (tableName: string, format = 'csv', limit = 100000) =>
    api.get(`/data-collection/export/${encodeURIComponent(tableName)}`, {
      params: { format, limit },
      responseType: 'blob',
    }),

  detectIndustry: () => api.get('/data-collection/industry/detect'),
  getIndustryTemplates: () => api.get('/data-collection/industry/templates'),

  connectDatabase: (data: Record<string, any>) => api.post('/data-collection/database/connect', data),
  getJoinSuggestions: () => api.get('/data-collection/join-suggestions'),
}
