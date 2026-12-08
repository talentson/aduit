// API 模块 - 仅导出对应真实后端路由的模块
import api from './client'

export { auditAPI } from './audit'
export { workbenchCaseAPI } from './workbenchCase'
export type {
  PreparationData,
  PreparationErrorData,
  PreparationField,
  PreparationGroup,
  PreparationIssue,
  PreparationPreflightIssue,
  PreparationPreflightResult,
  FieldSource,
  GateFinding,
  GateResult,
  WarningAcceptance,
  RenderResult,
  RenderedDocument,
  WorkpaperFile,
  WorkpaperGroup,
  WorkpaperIssue,
  WorkpaperOverview,
  WorkpaperText,
} from './workbenchCase'
export { authAPI } from './auth'
export { settingsAPI } from './settings'
export { knowledgeAPI, knowledgeGraphAPI } from './knowledge'
export type { GraphNode, GraphEdge, GraphData } from './knowledge'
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
export { findingsAPI } from './findings'
export type { AuditFindingRow, AuditFindingListResult } from './findings'
export { casesAPI, rulesAPI } from './cases'
export type { CaseItem, DomainRule } from './cases'
export { releaseAPI } from './release'
export type { CheckUpdateResponse } from './release'
export { aggregateAPI } from './aggregate'
export { knowledgeBulkAPI } from './knowledge-bulk'
export { workpapersAPI } from './workpapers'
export { dashboardV2API } from './dashboard-v2'
export { healthAPI } from './health'
export { systemAPI } from './system'
export { adminAPI } from './admin'
export { backupAPI } from './backup'
export { dbconnAPI } from './dbconn'
export { crossrefAPI } from './crossref'
export { stateAPI } from './state'
export { samplingAPI } from './sampling'
export { maskingAPI } from './masking'
export { surveyAPI } from './survey'

// 取证单 API — 对应后端 /projects/{project_id}/evidences 和 /projects/evidences/{id} 路由
// 后端证据端点嵌套在项目下,前端需传入 projectId
export const forensicsAPI = {
  list: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/projects/${projectId}/evidences`, opts?.signal ? { signal: opts.signal } : {}),
  create: (projectId: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/${projectId}/evidences`, data, opts?.signal ? { signal: opts.signal } : {}),
  update: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put(`/projects/evidences/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/projects/evidences/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  generateLegalProvisions: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidences/${id}/legal-provisions`, {}, opts?.signal ? { signal: opts.signal } : {}),
  getAIAssistance: (id: string, prompt: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidences/${id}/ai-assist`, { prompt }, opts?.signal ? { signal: opts.signal } : {}),
  /** AI自动生成取证单 — POST /projects/evidence/ai-generate */
  aiGenerate: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.post('/projects/evidence/ai-generate', { project_id: projectId }, opts?.signal ? { signal: opts.signal } : {}),
  /** 提交复核 (draft→pending) — POST /projects/evidence/{id}/review */
  review: (evidenceId: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidence/${evidenceId}/review`, {}, opts?.signal ? { signal: opts.signal } : {}),
  /** 复核通过 (pending→confirmed) — POST /projects/evidence/{id}/confirm */
  confirm: (evidenceId: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidence/${evidenceId}/confirm`, {}, opts?.signal ? { signal: opts.signal } : {}),
  /** 驳回 (pending→draft) — POST /projects/evidence/{id}/reject */
  reject: (evidenceId: string, reason?: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidence/${evidenceId}/reject`, reason ? { reason } : {}, opts?.signal ? { signal: opts.signal } : {}),
}

// 工作底稿 API — 对应后端 /workpapers 路由
// 注意:后端 list 端点要求 project_id 必填参数
export const workingPaperAPI = {
  list: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get('/workpapers/', { params: { project_id: projectId }, ...(opts?.signal ? { signal: opts.signal } : {}) }),
  get: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/workpapers/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  create: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/workpapers/', data, opts?.signal ? { signal: opts.signal } : {}),
  update: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put(`/workpapers/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/workpapers/${id}`, opts?.signal ? { signal: opts.signal } : {}),
  generateFromForensics: (forensicsId: string, template: string, opts?: { signal?: AbortSignal }) =>
    api.post('/workpapers/generate-from-forensics', { forensics_id: forensicsId, template }, opts?.signal ? { signal: opts.signal } : {}),
  /** 获取工作底稿关联的取证单列表 */
  listEvidences: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/workpapers/${id}/evidences`, opts?.signal ? { signal: opts.signal } : {}),
}
