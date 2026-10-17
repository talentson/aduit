import api from './client'

export const bankFlowAPI = {
  upload: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/bank-flow/import', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  analyze: (data?: Record<string, any>) => {
    return api.post('/bank-flow/analyze', data || {})
  },
  getSuspicious: (analysisId?: string, params?: Record<string, any>) => api.get('/bank-flow/analyze/suspicious', {
    params: { analysis_id: analysisId, ...(params || {}) },
  }),
  getPatterns: () => api.get('/bank-flow/analyze/patterns'),
  getAnomalies: (method?: string) => api.get('/bank-flow/analyze/anomalies', { params: { method } }),
  getVisualization: () => api.get('/bank-flow/visualization'),
  getStats: () => api.get('/bank-flow/stats'),
}
