import api from './client'

/** 平台管理 API — 对应后端 /admin 前缀路由 */
export const adminAPI = {
  /** 获取API密钥列表 — GET /admin/api-keys */
  getApiKeys: (opts?: { signal?: AbortSignal }) =>
    api.get('/admin/api-keys', opts?.signal ? { signal: opts.signal } : {}),

  /** 创建API密钥 — POST /admin/api-keys */
  createApiKey: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/admin/api-keys', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 删除API密钥 — DELETE /admin/api-keys/{id} */
  deleteApiKey: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete(`/admin/api-keys/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取Webhook列表 — GET /admin/webhooks */
  getWebhooks: (opts?: { signal?: AbortSignal }) =>
    api.get('/admin/webhooks', opts?.signal ? { signal: opts.signal } : {}),

  /** 创建Webhook — POST /admin/webhooks */
  createWebhook: (data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.post('/admin/webhooks', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取通知列表 — GET /admin/notifications */
  getNotifications: (opts?: { signal?: AbortSignal }) =>
    api.get('/admin/notifications', opts?.signal ? { signal: opts.signal } : {}),

  /** 获取租户列表 — GET /admin/tenants */
  getTenants: (opts?: { signal?: AbortSignal }) =>
    api.get('/admin/tenants', opts?.signal ? { signal: opts.signal } : {}),

  /** 获取平台统计数据 — GET /admin/platform-stats */
  getPlatformStats: (opts?: { signal?: AbortSignal }) =>
    api.get('/admin/platform-stats', opts?.signal ? { signal: opts.signal } : {}),
}
