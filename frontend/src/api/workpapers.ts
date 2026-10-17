import api from './client'

export const workpapersAPI = {
  list: (params?: { project_id?: string; status?: string; signal?: AbortSignal }) =>
    api.get('/workpapers', {
      params: {
        project_id: params?.project_id,
        status: params?.status,
      },
      ...(params?.signal ? { signal: params.signal } : {}),
    }),

  get: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/workpapers/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/workpapers', data, opts?.signal ? { signal: opts.signal } : {}),

  update: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put(`/workpapers/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),

  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/workpapers/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  submit: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/workpapers/${id}/submit`, {}, opts?.signal ? { signal: opts.signal } : {}),

  approve: (id: string, data?: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post(`/workpapers/${id}/approve`, data || {}, opts?.signal ? { signal: opts.signal } : {}),

  export: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/workpapers/${id}/export`, opts?.signal ? { signal: opts.signal } : {}),
}
