import api from './client'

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
  getAnomalies: (method?: string) => api.get<{ data?: any[] }>('/bank-flow/analyze/anomalies', { params: { method } }),
  getVisualization: () => api.get('/bank-flow/visualization'),
  getStats: () => api.get<{ data?: Record<string, unknown> }>('/bank-flow/stats'),
}
