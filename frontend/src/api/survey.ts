import api from './client'

export const surveyAPI = {
  submitNPS: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/survey/nps', data, opts?.signal ? { signal: opts.signal } : {}),

  getNPSStats: (opts?: { signal?: AbortSignal }) =>
    api.get('/survey/nps/stats', opts?.signal ? { signal: opts.signal } : {}),
}
