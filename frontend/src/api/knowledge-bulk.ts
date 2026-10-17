import api from './client'

export const knowledgeBulkAPI = {
  import: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/knowledge/bulk/import', data, opts?.signal ? { signal: opts.signal } : {}),

  export: (filters?: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.get('/knowledge/bulk/export', {
      params: filters,
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  getStatus: (taskId: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/knowledge/bulk/status/${taskId}`, opts?.signal ? { signal: opts.signal } : {}),

  deleteBatch: (ids: string[], opts?: { signal?: AbortSignal }) =>
    api.post('/knowledge/bulk/delete', { ids }, opts?.signal ? { signal: opts.signal } : {}),

  reindex: (opts?: { signal?: AbortSignal }) =>
    api.post('/knowledge/bulk/reindex', {}, opts?.signal ? { signal: opts.signal } : {}),
}
