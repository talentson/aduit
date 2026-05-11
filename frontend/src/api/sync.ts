import api from './client'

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
