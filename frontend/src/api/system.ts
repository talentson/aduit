import api from './client'

/** 系统配置 API — 对应后端 /system 路由 */
export const systemAPI = {
  /** 获取系统配置 — 对应 GET /system/config */
  getConfig: (opts?: { signal?: AbortSignal }) =>
    api.get<Record<string, unknown>>('/system/config', opts?.signal ? { signal: opts.signal } : {}),

  /** 获取系统设置 — 对应 GET /system/settings */
  getSettings: (opts?: { signal?: AbortSignal }) =>
    api.get<Record<string, unknown>>('/system/settings', opts?.signal ? { signal: opts.signal } : {}),

  /** 更新系统设置 — 对应 PUT /system/settings */
  updateSettings: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put<Record<string, unknown>>('/system/settings', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取系统指标 — 对应 GET /system/metrics */
  getMetrics: (opts?: { signal?: AbortSignal }) =>
    api.get<Record<string, unknown>>('/system/metrics', opts?.signal ? { signal: opts.signal } : {}),

  /** 获取系统信息 — 对应 GET /system/info */
  getInfo: (opts?: { signal?: AbortSignal }) =>
    api.get<Record<string, unknown>>('/system/info', opts?.signal ? { signal: opts.signal } : {}),
}
