import api from './client'
import type {
  AuditProject,
  CreateProjectRequest,
  Evidence,
  AuditTypeClassification,
  AuditFolderPlan,
} from '../types'

/** 审计项目 API — 对应后端 /projects 路由 */
export const auditAPI = {
  /** 获取项目列表（分页）— 对应 GET /projects/?page=&page_size= */
  list: (params?: { page?: number; page_size?: number; signal?: AbortSignal }) =>
    api.get<{ items: AuditProject[]; total: number; page: number; page_size: number }>('/projects/', {
      params: { page: params?.page ?? 1, page_size: params?.page_size ?? 50 },
      ...(params?.signal ? { signal: params.signal } : {}),
    }),

  /** 获取项目详情 — 对应 GET /projects/{id} */
  get: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get<AuditProject>(`/projects/${id}`, opts),

  /** 创建项目 — 对应 POST /projects/ */
  create: (data: CreateProjectRequest, opts?: { signal?: AbortSignal }) =>
    api.post<AuditProject>('/projects/', data, opts),

  /** 删除项目 — 对应 DELETE /projects/{id} */
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/projects/${id}`, opts),

  /** 获取项目列表（兼容旧调用）— 内部调用 list */
  getProjects: (opts?: { signal?: AbortSignal }) =>
    api.get<AuditProject[]>('/projects/', opts),

  /** 获取项目统计 — 对应 GET /projects/stats */
  getStats: (opts?: { signal?: AbortSignal }) =>
    api.get<{ total_projects: number; active_projects: number; total_evidences: number; pending_reviews: number }>('/projects/stats', opts),

  /** AI生成审计实施方案（双模式）— 对应 POST /projects/plan/generate */
  generatePlan: (data: {
    project_id: string
    mode: 'template' | 'documents'
    template_key?: string
    extra_requirements?: string
  }, opts?: { signal?: AbortSignal }) =>
    api.post<{ generated: boolean; content: string; template_name?: string; template_key?: string }>('/projects/plan/generate', data, opts),

  /** AI自动生成取证单 — 对应 POST /projects/evidence/ai-generate */
  aiGenerateEvidence: (data: {
    project_id: string
    document_ids?: string[]
  }, opts?: { signal?: AbortSignal }) =>
    api.post<{
      generated: boolean
      message: string
      project_id: string
      basic_situation: string
      evidences: Evidence[]
    }>('/projects/evidence/ai-generate', data, opts),

  /** 获取项目证据列表（分页）— 对应 GET /projects/{id}/evidences */
  listEvidences: (projectId: string, params?: { page?: number; page_size?: number; status?: string; signal?: AbortSignal }) =>
    api.get<{ items: Array<{
      id: string
      project_id: string
      basic_situation?: string
      issue: string
      regulation_basis?: string
      amount?: number
      severity?: string
      source_doc?: string
      status: string
      created_at: string
    }>; total: number; page: number; page_size: number }>(`/projects/${projectId}/evidences`, {
      params: { page: params?.page ?? 1, page_size: params?.page_size ?? 50, status: params?.status },
      ...(params?.signal ? { signal: params.signal } : {}),
    }),

  /** 确认/审核取证单 — 对应 POST /projects/evidence/{id}/confirm */
  confirmEvidence: (evidenceId: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidence/${evidenceId}/confirm`, {}, opts),

  /** 驳回取证单 — 对应 POST /projects/evidence/{id}/reject */
  rejectEvidence: (evidenceId: string, reason?: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/projects/evidence/${evidenceId}/reject`, { reason: reason || '' }, opts),

  /** 审计项目类型预识别 — 对应 POST /projects/classify */
  classify: (data: {
    name?: string
    description?: string
    audit_object?: string
    audit_scope?: string
    extra_text?: string
    use_llm?: boolean
  }, opts?: { signal?: AbortSignal }) =>
    api.post<{ classification: AuditTypeClassification; folder_plan: AuditFolderPlan }>('/projects/classify', data, opts),

  /** 获取项目资料目录结构与现状 — 对应 GET /projects/{id}/structure */
  getStructure: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get<{ project_id: string; audit_type: string | null; folder_plan: AuditFolderPlan; files: string[] }>(`/projects/${projectId}/structure`, opts),

  /** (重新)生成标准资料/成果目录 — 对应 POST /projects/{id}/scaffold */
  scaffold: (projectId: string, data?: { audit_type?: string; force?: boolean }, opts?: { signal?: AbortSignal }) =>
    api.post<{ project_id: string; audit_type: string; type_name: string; created_dirs: number; readme: string }>(`/projects/${projectId}/scaffold`, data || {}, opts),

  /** 自动归类并规范命名上传资料 — 对应 POST /projects/{id}/organize */
  organize: (projectId: string, data?: { dry_run?: boolean }, opts?: { signal?: AbortSignal }) =>
    api.post<{
      total: number
      organized: number
      skipped: number
      by_folder: Record<string, number>
      mappings: { original: string; renamed: string; target_folder: string; category: string; action: string }[]
      unmatched: string[]
    }>(`/projects/${projectId}/organize`, data || {}, opts),
}
