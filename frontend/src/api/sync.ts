import api from './client'
import type { CreateSyncTaskRequest, UpdateSyncTaskRequest, SyncStats } from '../types'

export const syncAPI = {
  list: (opts?: { signal?: AbortSignal }) => api.get('/sync/tasks', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: CreateSyncTaskRequest, opts?: { signal?: AbortSignal }) => api.post('/sync/tasks', data, opts?.signal ? { signal: opts.signal } : {}),
  update: (id: string, data: UpdateSyncTaskRequest, opts?: { signal?: AbortSignal }) => api.put(`/sync/tasks/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) => api.delete(`/sync/tasks/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  getImportTasks: (opts?: { signal?: AbortSignal }) => api.get<{ data?: any[] }>('/sync/import-tasks', opts?.signal ? { signal: opts.signal } : {}),
  getExportTasks: (opts?: { signal?: AbortSignal }) => api.get<{ data?: any[] }>('/sync/export-tasks', opts?.signal ? { signal: opts.signal } : {}),
  getStats: (opts?: { signal?: AbortSignal }) => api.get<{ data?: SyncStats }>('/sync/stats', opts?.signal ? { signal: opts.signal } : {}),
  cancelTask: (taskId: string, opts?: { signal?: AbortSignal }) => api.post(`/sync/tasks/${taskId}/cancel`, undefined, opts?.signal ? { signal: opts.signal } : {}),
  retryTask: (taskId: string, opts?: { signal?: AbortSignal }) => api.post(`/sync/tasks/${taskId}/retry`, undefined, opts?.signal ? { signal: opts.signal } : {}),
  downloadTemplate: (fileType: string, opts?: { signal?: AbortSignal }) =>
    api.get('/sync/template', { params: { file_type: fileType }, responseType: 'blob', ...(opts?.signal ? { signal: opts.signal } : {}) }),
}

export const projectSyncAPI = {
  getProjectSyncStatus: (projectId: string, opts?: { signal?: AbortSignal }) => api.get<{ data?: any }>(`/audit/projects/${projectId}/sync-status`, opts),
  syncProject: (projectId: string, opts?: { signal?: AbortSignal }) => api.post(`/audit/projects/${projectId}/sync`, undefined, opts),
  getSyncLogs: (projectId: string, opts?: { signal?: AbortSignal }) => api.get(`/audit/projects/${projectId}/sync-logs`, opts),
}
