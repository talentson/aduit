import api from './client'
import type { AxiosRequestConfig, AxiosResponse } from 'axios'
import type { Document } from '../types'

/** 文档列表结果 — 对应后端 GET /documents/ 经 api_success 解包后的结构
 *  (client.ts 响应拦截器会把 { code:0, data:{items,total,...} } 解包为 data 本身) */
export interface DocumentListResult {
  items: Document[]
  total: number
  page: number
  page_size: number
  __meta?: Record<string, unknown>
}

/** 文档管理 API — 对应后端 /documents 路由 */
export const documentAPI = {
  /**
   * 上传文档 — 对应 POST /documents/upload
   * 使用 multipart/form-data，支持上传进度回调
   */
  upload: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/upload', formData, {
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
      timeout: 120000,
    }),

  /**
   * 上传并提取文本 — 对应 POST /documents/extract
   * 上传文档后直接提取文本内容
   */
  extract: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/extract', formData, {
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
      timeout: 120000,
    }),

  /**
   * 端到端文档处理 — 对应 POST /documents/process
   * 上传→校验→落盘→文本提取→(OCR兜底)→返回结构化结果
   */
  process: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/process', formData, {
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
      timeout: 120000,
    }),

  /** 解析文档 — 对应 POST /documents/parse */
  parse: (formData: FormData, opts?: { signal?: AbortSignal }) =>
    api.post('/documents/parse', formData, {
      ...(opts?.signal ? { signal: opts.signal } : {}),
      timeout: 120000,
    }),

  /** 获取文档列表 — 对应 GET /documents/（后端已实现，返回分页包裹结构 { items, total, page, page_size }） */
  list: (opts?: { signal?: AbortSignal }) =>
    api.get<DocumentListResult>('/documents/', opts),

  /** 生成报告 — 对应 POST /documents/generate（预留） */
  generateReport: (data: { template: string; project_id: string }, opts?: { signal?: AbortSignal }) =>
    api.post('/documents/generate', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 预览文档（兼容旧调用） */
  preview: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/documents/${id}/preview`, opts?.signal ? { signal: opts.signal } : {}),

  /** 下载文档（兼容旧调用）— 返回 { blob, filename } */
  download: async (id: string, opts?: { signal?: AbortSignal }) => {
    const response = await api.get<AxiosResponse>(`/documents/${id}/download`, {
      responseType: 'blob',
      ...(opts?.signal ? { signal: opts.signal } : {}),
      _rawResponse: true,
    } as AxiosRequestConfig)
    const blob = (response as unknown as AxiosResponse)?.data || response
    let filename = ''
    const disposition = (response as unknown as AxiosResponse)?.headers?.['content-disposition'] || (response as unknown as AxiosResponse)?.headers?.['Content-Disposition']
    if (disposition) {
      const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
      if (utf8Match) {
        filename = decodeURIComponent(utf8Match[1])
      } else {
        const match = disposition.match(/filename="?([^";]+)"?/i)
        if (match) filename = match[1]
      }
    }
    return { blob, filename }
  },

  /** 获取内联预览blob URL（用于图片/PDF在iframe/img中显示，自动附带认证token） */
  viewUrl: async (id: string, opts?: { signal?: AbortSignal }) => {
    const response = await api.get(`/documents/${id}/download`, {
      responseType: 'blob',
      params: { inline: 1 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
      _rawResponse: true,
    } as AxiosRequestConfig)
    const blob = (response as unknown as AxiosResponse)?.data || response
    return URL.createObjectURL(blob as Blob)
  },

  /** 删除文档（兼容旧调用） */
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/documents/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 智能分析文档 — 对应 POST /documents/{id}/analyze
   *  提取关键数据、附件、识别潜在审计问题
   */
  analyze: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/documents/${id}/analyze`, {}, opts?.signal ? { signal: opts.signal } : {}),

  /** 生成DOCX文书 — 对应 POST /documents/generate
   *  生成排版规范的审计文书(DOCX格式)
   */
  generateDocument: (data: {
    template: string
    project_id?: string
    variables?: Record<string, unknown>
  }, opts?: { signal?: AbortSignal }) =>
    api.post('/documents/generate', data, opts?.signal ? { signal: opts.signal } : {}),

  /**
   * 批量上传文档（支持多文件夹+压缩包自动解压）— 对应 POST /documents/upload-batch
   */
  uploadBatch: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/upload-batch', formData, {
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
      timeout: 300000,
    }),

  /**
   * 获取项目关联的所有文档 — 对应 GET /documents/project/{project_id}
   */
  listProjectDocuments: (projectId: string, opts?: { include_text?: boolean; signal?: AbortSignal }) =>
    api.get(`/documents/project/${projectId}`, {
      params: { include_text: opts?.include_text ? 1 : 0 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),
}
