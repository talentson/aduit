import api from './client'

export const crossrefAPI = {
  getStats: (opts?: { signal?: AbortSignal }) =>
    api.get('/crossref/stats', opts?.signal ? { signal: opts.signal } : {}),

  search: (params?: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.get('/crossref/search', {
      params,
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  getReferences: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/crossref/${id}/references`, opts?.signal ? { signal: opts.signal } : {}),
}
