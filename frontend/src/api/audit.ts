import api from './client'
import type { AuditProject, CreateProjectRequest } from '../types'

/** 审计项目 API — 对应后端 /projects 路由 */
export const auditAPI = {
  /** 获取项目列表（分页）— 对应 GET /projects/?page=&page_size= */
  list: (params?: { page?: number; page_size?: number; signal?: AbortSignal }) =>
    api.get<AuditProject[]>('/projects/', {
      params: { page: params?.page ?? 1, page_size: params?.page_size ?? 20 },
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
}
