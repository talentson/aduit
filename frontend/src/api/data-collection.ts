import api from './client'

export const dataCollectionAPI = {
  collect: (data: Record<string, any>) => api.post('/data-collection/collect', data),
  getStatistics: () => api.get('/data-collection/statistics'),
  list: (params?: Record<string, any>) => api.get('/data-collection', { params }),
  getById: (id: string) => api.get(`/data-collection/${id}`),
  cancel: (id: string) => api.post(`/data-collection/${id}/cancel`),
}
