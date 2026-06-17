import api from './client'

export const dataCollectionAPI = {
  collect: (data: Record<string, any>) => api.post<{ success: boolean }>('/data-collection/collect', data),
  getStatistics: () => api.get<{ data?: any[] }>('/data-collection/statistics'),

  createTask: (data: { project_id: string; task_type: string; config?: Record<string, any> }) =>
    api.post('/data-collection/tasks', data),

  uploadFile: (file: File, projectId: string) => {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('project_id', projectId)
    return api.post('/data-collection/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  getTaskProgress: (taskId: string) =>
    api.get(`/data-collection/tasks/${taskId}/progress`),

  getProjectItems: (projectId: string, params?: { page?: number; page_size?: number }) =>
    api.get(`/data-collection/projects/${projectId}/items`, { params }),

  batchImport: (data: { items: Record<string, any>[]; strategy?: string }) =>
    api.post('/data-collection/batch-import', data),
}
