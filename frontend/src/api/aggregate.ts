import api from './client'

export const aggregateAPI = {
  getDashboard: (opts?: { signal?: AbortSignal }) =>
    api.get('/aggregate/dashboard', opts?.signal ? { signal: opts.signal } : {}),

  getHealthSummary: (opts?: { signal?: AbortSignal }) =>
    api.get('/aggregate/health-summary', opts?.signal ? { signal: opts.signal } : {}),

  getProjectSummary: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/aggregate/project-summary', {
      params: { project_id: projectId },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),
}
