import api from './client'

export const dashboardV2API = {
  getOverview: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/overview', opts?.signal ? { signal: opts.signal } : {}),

  getProjectMetrics: (projectId: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/dashboard/v2/projects/${projectId}/metrics`, opts?.signal ? { signal: opts.signal } : {}),

  getRiskDistribution: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/risk-distribution', opts?.signal ? { signal: opts.signal } : {}),

  getWorkload: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/workload', opts?.signal ? { signal: opts.signal } : {}),

  /**
   * 深度健康检查 — 对应 `GET /api/v1/dashboard/v2/health-deep`（`app/api/dashboard_v2.py:104`）。
   *
   * 这是首页「系统健康状态」唯一能用的真源：它真的往缓存里写一次再读回来、并调
   * `db.health()`；`overall` 只有在两项都过的时候才是 `ok`。
   * 首页以前不叫它，直接把 `status: 'healthy'` 写死在渲染层（数据库断了也亮绿点）。
   * 权限只要登录（`get_current_user`），普通审计员拿得到。
   */
  getHealthDeep: (opts?: { signal?: AbortSignal }) =>
    api.get('/dashboard/v2/health-deep', opts?.signal ? { signal: opts.signal } : {}),
}
