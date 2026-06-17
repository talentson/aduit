// 报告生成 API 模块 - 对应后端 /api/v1/reports/* (R16-R17)
// Round 16-17 统一前后端报告接口,使用与 knowledge/audit 模块一致的风格。
// 后端路由前缀: app/api/v1/router.py -> router.include_router(report_v2_router, prefix="/reports")
import api from './client'

// ──────────────────────────────────────────────────────────
// 类型定义 - 与后端 Pydantic schemas 对齐
// ──────────────────────────────────────────────────────────

export type ReportRiskLevel = 'low' | 'medium' | 'high'
export type ReportFormat = 'markdown' | 'html' | 'json'
export type ReportStatus = 'draft' | 'final' | 'archived'
export type TemplateFormat = 'markdown' | 'html'

export interface ReportIssue {
  issue: string
  severity?: string
  amount?: number | string
  regulation_basis?: string
  description?: string
  [k: string]: unknown
}

export interface GenerateReportRequest {
  project_id: string
  project_name: string
  issues?: ReportIssue[]
  total_amount?: number
  risk_level?: ReportRiskLevel
  summary?: string
  workpaper_conclusion?: string
  audit_period?: string | null
  template_id?: string | null
  format?: ReportFormat
  title?: string | null
}

export interface Report {
  id: string
  project_id: string
  title: string
  summary: string
  risk_level: ReportRiskLevel
  format: ReportFormat
  byte_size: number
  issues_count: number
  high_severity_count: number
  medium_severity_count: number
  total_amount: number
  status: ReportStatus
  version: number
  generated_by: string | null
  created_at: string | null
  updated_at: string | null
  content?: string
  task_id?: string
}

export interface ReportListResponse {
  items: Report[]
  total: number
  page: number
  page_size: number
}

export interface ReportTemplate {
  id: string
  name: string
  description: string
  format: TemplateFormat
  is_builtin: boolean
  variables: string[]
  content: string
  created_at: string | null
}

export interface CreateTemplateRequest {
  name: string
  description?: string
  format?: TemplateFormat
  content: string
  variables?: string[]
}

export interface TemplateListResponse {
  items: ReportTemplate[]
  total: number
}

export interface TemplatePreviewResponse {
  template_id: string
  template_name: string
  format: TemplateFormat
  content: string
  byte_size: number
}

// ──────────────────────────────────────────────────────────
// API 调用
// ──────────────────────────────────────────────────────────

export const reportAPI = {
  /** 创建报告(从 issues 直接生成) — POST /reports/ */
  generate: (data: GenerateReportRequest, opts?: { signal?: AbortSignal }) =>
    api.post<Report>('/reports/', data, opts),

  /** 从项目自动汇总生成报告 — POST /reports/from-project/{id}
   *
   * `idempotency_key` 相同 key 的请求只产生一份报告(后端 5 分钟 TTL)。
   */
  generateFromProject: (
    projectId: string,
    params: {
      format?: ReportFormat
      template_id?: string | null
      idempotency_key?: string
    } = {},
    opts?: { signal?: AbortSignal },
  ) =>
    api.post<Report>(`/reports/from-project/${projectId}`, null, {
      params,
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 列出报告 — GET /reports/ */
  list: (
    params: {
      project_id?: string
      page?: number
      page_size?: number
    } = {},
    opts?: { signal?: AbortSignal },
  ) =>
    api.get<ReportListResponse>('/reports/', {
      params,
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 获取报告详情(含 content) — GET /reports/{id} */
  get: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get<Report>(`/reports/${id}`, opts),

  /** 下载报告(原始字节流) — GET /reports/{id}/download
   *
   * 返回 Blob,前端可通过 URL.createObjectURL 触发下载。
   */
  download: async (id: string, opts?: { signal?: AbortSignal }): Promise<Blob> => {
    // 用底层 axios 处理二进制流(避免被 response interceptor 包装)
    const { default: axios } = await import('axios')
    const { useAuthStore } = await import('../stores/auth')
    const { token } = useAuthStore.getState()
    const baseURL = import.meta.env.VITE_API_BASE_URL || '/api/v1'
    const res = await axios.get(`${baseURL}/reports/${id}/download`, {
      responseType: 'blob',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal: opts?.signal,
    })
    return res.data as Blob
  },

  /** 定稿报告 — POST /reports/{id}/finalize */
  finalize: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post<Report>(`/reports/${id}/finalize`, null, opts),

  /** 归档报告 — POST /reports/{id}/archive */
  archive: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post<Report>(`/reports/${id}/archive`, null, opts),

  /** 删除报告 — DELETE /reports/{id} */
  remove: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete<{ deleted: boolean; id: string }>(`/reports/${id}`, opts),

  /** 列出模板 — GET /reports/templates */
  listTemplates: (opts?: { signal?: AbortSignal }) =>
    api.get<TemplateListResponse>('/reports/templates', opts),

  /** 创建自定义模板 — POST /reports/templates */
  createTemplate: (data: CreateTemplateRequest, opts?: { signal?: AbortSignal }) =>
    api.post<ReportTemplate>('/reports/templates', data, opts),

  /** 预览模板渲染结果 — POST /reports/templates/{id}/preview */
  previewTemplate: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post<TemplatePreviewResponse>(`/reports/templates/${id}/preview`, null, opts),
}

// 兼容命名(部分旧组件可能直接用 reportService / reportGenerator)
export const reportService = reportAPI
export const reportGenerator = {
  generate: reportAPI.generate,
  generateFromProject: reportAPI.generateFromProject,
}

export default reportAPI
