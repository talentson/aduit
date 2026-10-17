import api from './client'

export const maskingAPI = {
  getRules: (opts?: { signal?: AbortSignal }) =>
    api.get('/masking/rules', opts?.signal ? { signal: opts.signal } : {}),

  createRule: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/masking/rules', data, opts?.signal ? { signal: opts.signal } : {}),

  updateRule: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put(`/masking/rules/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),

  deleteRule: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/masking/rules/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  mask: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/masking/apply', data, opts?.signal ? { signal: opts.signal } : {}),
}
