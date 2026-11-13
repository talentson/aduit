import api from './client'

/** 仪表盘 API — 对应后端 /dashboard 路由 */
export const dashboardAPI = {
  /** 获取项目统计（兼容旧调用）— 对应 GET /projects/stats */
  getStats: () => api.get('/projects/stats'),

  /** 获取仪表盘汇总数据 — 对应 GET /dashboard/summary */
  getSummary: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/summary', opts),

  /** 获取趋势数据 — 对应 GET /dashboard/trends?metric=&granularity=&bucket_count= */
  getTrends: (params?: { metric?: string; granularity?: string; bucket_count?: number; signal?: AbortSignal }) =>
    api.get('/dashboard/trends', {
      params: {
        metric: params?.metric ?? 'evidences',
        granularity: params?.granularity ?? 'day',
        bucket_count: params?.bucket_count ?? 14,
      },
      ...(params?.signal ? { signal: params.signal } : {}),
    }),

  /** 获取易失活动日志（最近）— 对应 GET /dashboard/activity-log/recent
   *
   * N107：这是进程内内存日志（重启即丢、不写哈希链），响应自带
   * `authoritative=false / volatile=true`。可验链的审计轨迹走 `/audit-events`。
   */
  getAuditLog: (params?: { limit?: number; signal?: AbortSignal }) =>
    api.get('/dashboard/activity-log/recent', {
      params: { limit: params?.limit ?? 50 },
      ...(params?.signal ? { signal: params.signal } : {}),
    }),

  /** 获取易失活动日志统计 — 对应 GET /dashboard/activity-log/stats */
  getAuditLogStats: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/activity-log/stats', opts),
}
