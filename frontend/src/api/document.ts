import api from './client'
import type { Document } from '../types'

/** 文档管理 API — 对应后端 /documents 路由 */
export const documentAPI = {
  /**
   * 上传文档 — 对应 POST /documents/upload
   * 使用 multipart/form-data，支持上传进度回调
   */
  upload: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
    }),

  /**
   * 上传并提取文本 — 对应 POST /documents/extract
   * 上传文档后直接提取文本内容
   */
  extract: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/extract', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
    }),

  /**
   * 端到端文档处理 — 对应 POST /documents/process
   * 上传→校验→落盘→文本提取→(OCR兜底)→返回结构化结果
   */
  process: (formData: FormData, opts?: { signal?: AbortSignal; onUploadProgress?: (progressEvent: { loaded: number; total?: number }) => void }) =>
    api.post('/documents/process', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      ...(opts?.signal ? { signal: opts.signal } : {}),
      ...(opts?.onUploadProgress ? { onUploadProgress: opts.onUploadProgress } : {}),
    }),

  /** 解析文档 — 对应 POST /documents/parse */
  parse: (formData: FormData, opts?: { signal?: AbortSignal }) =>
    api.post('/documents/parse', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 获取文档列表 — 对应 GET /documents/（预留，后端可能未实现列表端点） */
  list: (opts?: { signal?: AbortSignal }) =>
    api.get<Document[]>('/documents/', opts),

  /** 生成报告 — 对应 POST /documents/generate（预留） */
  generateReport: (data: { template: string; project_id: string }, opts?: { signal?: AbortSignal }) =>
    api.post('/documents/generate', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 预览文档（兼容旧调用） */
  preview: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/documents/${id}/preview`, opts?.signal ? { signal: opts.signal } : {}),

  /** 下载文档（兼容旧调用） */
  download: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/documents/${id}/download`, { responseType: 'blob', ...(opts?.signal ? { signal: opts.signal } : {}) }),

  /** 删除文档（兼容旧调用） */
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/documents/${id}`, opts?.signal ? { signal: opts.signal } : {}),
}
