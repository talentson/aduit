import api from './client'

export const dbconnAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/dbconn', opts?.signal ? { signal: opts.signal } : {}),

  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/dbconn', data, opts?.signal ? { signal: opts.signal } : {}),

  test: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/dbconn/${id}/test`, undefined, opts?.signal ? { signal: opts.signal } : {}),

  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/dbconn/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  getTables: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/dbconn/${id}/tables`, opts?.signal ? { signal: opts.signal } : {}),
}
