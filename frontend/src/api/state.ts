import api from './client'

export const stateAPI = {
  getCurrent: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/state/current', {
      params: { project_id: projectId },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  save: (projectId: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/state/save', { project_id: projectId, ...data }, opts?.signal ? { signal: opts.signal } : {}),

  getMetrics: (opts?: { signal?: AbortSignal }) =>
    api.get('/state/metrics', opts?.signal ? { signal: opts.signal } : {}),

  getHistory: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/state/history', {
      params: { project_id: projectId },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),
}
