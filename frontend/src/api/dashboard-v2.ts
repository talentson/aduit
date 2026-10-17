import api from './client'

export const dashboardV2API = {
  getOverview: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/overview', opts?.signal ? { signal: opts.signal } : {}),

  getProjectMetrics: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/dashboard/v2/projects/${projectId}/metrics`, opts?.signal ? { signal: opts.signal } : {}),

  getRiskDistribution: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/risk-distribution', opts?.signal ? { signal: opts.signal } : {}),

  getWorkload: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/workload', opts?.signal ? { signal: opts.signal } : {}),
}
