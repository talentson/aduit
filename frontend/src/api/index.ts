// API 模块 - 仅导出对应真实后端路由的模块
import api from './client'
import { auditAPI } from './audit'
import { bidReviewAPI } from './bid-review'
import { bankFlowAPI } from './bank-flow'
import { syncAPI, projectSyncAPI } from './sync'
import { knowledgeAPI } from './knowledge'
import { dataCollectionAPI } from './data-collection'

export { auditAPI } from './audit'
export { authAPI } from './auth'
export { settingsAPI } from './settings'
export { knowledgeAPI, knowledgeGraphAPI } from './knowledge'
export { analysisAPI, aiAPI } from './ai'
export { documentAPI } from './document'
export { bidReviewAPI } from './bid-review'
export { bankFlowAPI } from './bank-flow'
export { syncAPI, projectSyncAPI } from './sync'
export { dataCollectionAPI } from './data-collection'
export { reportAPI, reportService, reportGenerator } from './report'
export type {
  Report,
  ReportTemplate,
  ReportFormat,
  ReportRiskLevel,
  ReportStatus,
  ReportIssue,
  GenerateReportRequest,
  CreateTemplateRequest,
  ReportListResponse,
  TemplateListResponse,
  TemplatePreviewResponse,
} from './report'
export { realtimeAPI, subscribeSSE, subscribeTaskProgress, connectWS } from './realtime'
export type {
  RealtimeMessage,
  TaskProgressEvent,
  TaskCompletionEvent,
  SSEOptions,
  SSEHandler,
  SSESubscription,
  WSConnection,
} from './realtime'
export { default as api } from './client'
export { dashboardAPI } from './dashboard'

// 取证单 API — 对应后端 /evidences 路由（复用 auditAPI 的证据端点）
export const forensicsAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/evidences/', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/evidences/', data, opts?.signal ? { signal: opts.signal } : {}),
  update: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put(`/evidences/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/evidences/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  generateLegalProvisions: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/evidences/${id}/legal-provisions`, {}, opts?.signal ? { signal: opts.signal } : {}),
  getAIAssistance: (id: string, prompt: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/evidences/${id}/ai-assist`, { prompt }, opts?.signal ? { signal: opts.signal } : {}),
}

// 工作底稿 API — 对应后端 /workpapers 路由
export const workingPaperAPI = {
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/workpapers/', opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/workpapers/', data, opts?.signal ? { signal: opts.signal } : {}),
  update: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put(`/workpapers/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/workpapers/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  generateFromForensics: (forensicsId: string, template: string, opts?: { signal?: AbortSignal }) =>
    api.post('/workpapers/generate-from-forensics', { forensics_id: forensicsId, template }, opts?.signal ? { signal: opts.signal } : {}),
}
