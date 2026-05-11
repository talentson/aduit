import api from './client'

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
