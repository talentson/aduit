import api from './client'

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
