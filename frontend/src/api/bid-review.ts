import api from './client'
import { useAuthStore } from '../stores/auth'

const collusionAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/collusion/records', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/collusion/records', data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/bid-review/collusion/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  runDetection: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/collusion/detect', { project_id: projectId }, opts?.signal ? { signal: opts.signal } : {}),
  getResults: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/collusion/results', { params: { project_id: projectId }, ...(opts?.signal ? { signal: opts.signal } : {}) }),
  getSimilarityMatrix: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/collusion/similarity-matrix', { params: { project_id: projectId }, ...(opts?.signal ? { signal: opts.signal } : {}) }),
}

const complianceAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/compliance/records', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/compliance/records', data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/bid-review/compliance/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  getById: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/compliance/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  runCheck: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/compliance/check', { project_id: projectId }, opts?.signal ? { signal: opts.signal } : {}),
  getResults: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/compliance/results', { params: { project_id: projectId }, ...(opts?.signal ? { signal: opts.signal } : {}) }),
}

const fullReviewAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/full-review/records', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/full-review/records', data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/bid-review/full-review/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  getById: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/full-review/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  runFullReview: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/full-review/run', { project_id: projectId }, opts?.signal ? { signal: opts.signal } : {}),
}

const reportsAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/reports', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/reports', data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/bid-review/reports/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  getById: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/reports/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  download: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/reports/${id}/download`, { responseType: 'blob', ...(opts?.signal ? { signal: opts.signal } : {}) }),
}

export const bidReviewAPI = {
  analyzeCompliance: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/compliance/analyze', { document_text: documentText, title }, opts?.signal ? { signal: opts.signal } : {}),

  analyzeComplianceStream: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) => {
    const token = useAuthStore.getState().token
    const baseUrl = import.meta.env.VITE_API_BASE_URL || ''
    const fetchOpts: RequestInit = {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ document_text: documentText, title }),
    }
    if (opts?.signal) fetchOpts.signal = opts.signal
    return fetch(`${baseUrl}/api/v1/bid-review/compliance/analyze-stream`, fetchOpts)
  },

  analyzeCollusion: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/collusion/analyze', { document_text: documentText, title }, opts?.signal ? { signal: opts.signal } : {}),

  analyzeCollusionStream: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) => {
    const token = useAuthStore.getState().token
    const baseUrl = import.meta.env.VITE_API_BASE_URL || ''
    const fetchOpts: RequestInit = {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ document_text: documentText, title }),
    }
    if (opts?.signal) fetchOpts.signal = opts.signal
    return fetch(`${baseUrl}/api/v1/bid-review/collusion/analyze-stream`, fetchOpts)
  },

  analyzeFullReview: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/full-review/analyze', { document_text: documentText, title }, opts?.signal ? { signal: opts.signal } : {}),

  listRecords: (reviewType?: string, opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/records', { params: { review_type: reviewType }, ...(opts?.signal ? { signal: opts.signal } : {}) }),

  createRecord: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/records', data, opts?.signal ? { signal: opts.signal } : {}),

  getRecord: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  deleteRecord: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/bid-review/records/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  collusion: collusionAPI,
  compliance: complianceAPI,
  fullReview: fullReviewAPI,
  reports: reportsAPI,
}
