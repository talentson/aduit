import api from './client'

export const samplingAPI = {
  getMethods: (opts?: { signal?: AbortSignal }) =>
    api.get('/sampling/methods', opts?.signal ? { signal: opts.signal } : {}),

  createTask: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/sampling/tasks', data, opts?.signal ? { signal: opts.signal } : {}),

  getTask: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/sampling/tasks/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  getResults: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/sampling/tasks/${id}/results`, opts?.signal ? { signal: opts.signal } : {}),
}
