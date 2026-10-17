import api from './client'

/** 健康检查 API — 对应后端健康检查端点 */
export const healthAPI = {
  /** 存活检查 — 对应 GET /healthz */
  getLiveness: (opts?: { signal?: AbortSignal }) =>
    api.get<{ status: string }>('/healthz', opts?.signal ? { signal: opts.signal } : {}),

  /** 就绪检查 — 对应 GET /readyz */
  getReadiness: (opts?: { signal?: AbortSignal }) =>
    api.get<{ status: string }>('/readyz', opts?.signal ? { signal: opts.signal } : {}),

  /** 依赖健康状态 — 对应 GET /healthz/dependencies */
  getDependencies: (opts?: { signal?: AbortSignal }) =>
    api.get<Record<string, { status: string; latency_ms?: number; error?: string }>>('/healthz/dependencies', opts?.signal ? { signal: opts.signal } : {}),

  /** 简单ping检查 — 对应 GET /api/_health_ping */
  ping: (opts?: { signal?: AbortSignal }) =>
    api.get<string>('/api/_health_ping', opts?.signal ? { signal: opts.signal } : {}),
}
