import api from './client'
import type { AxiosRequestConfig, AxiosResponse } from 'axios'

/** 备份管理 API — 对应后端 /backup 前缀路由 */
export const backupAPI = {
  /** 获取备份列表 — GET /backup/list */
  list: (opts?: { signal?: AbortSignal }) =>
    api.get('/backup/list', opts?.signal ? { signal: opts.signal } : {}),

  /** 创建备份 — POST /backup/create */
  create: (opts?: { signal?: AbortSignal }) =>
    api.post('/backup/create', {}, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取备份状态 — GET /backup/status/{id} */
  getStatus: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/backup/status/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 恢复备份 — POST /backup/restore/{id} */
  restore: (id: string, opts?: { signal?: AbortSignal }) =>
    api.post(`/backup/restore/${id}`, {}, opts?.signal ? { signal: opts.signal } : {}),

  /** 删除备份 — DELETE /backup/{id} */
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/backup/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 下载备份 — GET /backup/download/{id} */
  download: async (id: string, opts?: { signal?: AbortSignal }) => {
    const response = await api.get<AxiosResponse>(`/backup/download/${id}`, {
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
}
