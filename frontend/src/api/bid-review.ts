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
    const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
    const fetchOpts: RequestInit = {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ document_text: documentText, title }),
    }
    if (opts?.signal) fetchOpts.signal = opts.signal
    return fetch(`${baseUrl}/bid-review/compliance/analyze-stream`, fetchOpts)
  },

  analyzeCollusion: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/collusion/analyze', { document_text: documentText, title }, opts?.signal ? { signal: opts.signal } : {}),

  analyzeCollusionStream: (documentText: string, title?: string, opts?: { signal?: AbortSignal }) => {
    const token = useAuthStore.getState().token
    const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
    const fetchOpts: RequestInit = {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ document_text: documentText, title }),
    }
    if (opts?.signal) fetchOpts.signal = opts.signal
    return fetch(`${baseUrl}/bid-review/collusion/analyze-stream`, fetchOpts)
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

  uploadDocuments: (
    files: File[],
    projectName: string,
    opts?: { signal?: AbortSignal }
  ) => {
    const formData = new FormData()
    formData.append('project_name', projectName)
    files.forEach(f => formData.append('files', f))
    const token = useAuthStore.getState().token
    const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
    const fetchOpts: RequestInit = {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    }
    if (opts?.signal) fetchOpts.signal = opts.signal
    return fetch(`${baseUrl}/bid-review/documents/upload`, fetchOpts).then(r => {
      if (!r.ok) throw new Error(`上传失败: ${r.status} ${r.statusText}`)
      return r.json()
    })
  },

  getBatchResult: (batchId: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/documents/batch/${batchId}`, opts?.signal ? { signal: opts.signal } : {}),

  getImageMatches: (batchId: string, severity?: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/bid-review/documents/batch/${batchId}/image-matches`, {
      params: severity ? { severity } : {},
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  getImageUrl: (imageId: string) =>
    `${import.meta.env.VITE_API_BASE_URL || '/api/v1'}/bid-review/documents/image/${imageId}`,

  getSupportedFormats: (opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/collusion/supported-formats', opts?.signal ? { signal: opts.signal } : {}),

  detectCollusion: (data: { project_name: string; control_price?: number; bidders?: unknown[] }, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/collusion/detect', data, opts?.signal ? { signal: opts.signal } : {}),

  screenCrossProject: (projects: unknown[], opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/collusion/screen-cross-project', { projects }, opts?.signal ? { signal: opts.signal } : {}),

  assessEvidenceChain: (detectionId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/bid-review/collusion/evidence-chain', { params: { detection_id: detectionId }, ...(opts?.signal ? { signal: opts.signal } : {}) }),

  runComplianceCheck: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/compliance/check', data, opts?.signal ? { signal: opts.signal } : {}),

  runFullReview: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/bid-review/full-review/run', data, opts?.signal ? { signal: opts.signal } : {}),

  collusion: collusionAPI,
  compliance: complianceAPI,
  fullReview: fullReviewAPI,
  reports: reportsAPI,
}
