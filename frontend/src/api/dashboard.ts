import api from './client'

export const dashboardAPI = {
  getKPICards: () => api.get('/dashboard/kpi'),
  getIssuesDistribution: () => api.get('/dashboard/issues/distribution'),
  getMonthlyTrend: () => api.get('/dashboard/issues/trend'),
  getIssuesTable: (params?: { page?: number; page_size?: number }) =>
    api.get('/dashboard/issues', { params }),
  getSystemHealth: () => api.get('/dashboard/health'),
  getRealtimeMetrics: () => api.get('/dashboard/metrics'),
  getRecentActivities: (limit?: number) => api.get('/dashboard/activities', { params: { limit } }),
  exportData: (type: string, format: 'csv' | 'json') =>
    api.get(`/dashboard/export/${type}`, { params: { format } }),
}
