/*
 * 可视化仪表盘API服务
 */

import api from './api'

export interface KPICard {
  id: string
  title: string
  value: number | string
  change: number
  trend: 'up' | 'down'
  icon: string
}

export interface ChartData {
  labels: string[]
  values: number[]
  title: string
}

export interface PieChartData {
  name: string
  value: number
  percentage: number
}

export interface Issue {
  id: string
  title: string
  category: string
  severity: string
  status: string
  audit_target: string
  detected_date: string
  confidence: number
}

export interface Audit {
  id: string
  name: string
  type: string
  status: string
  target: string
  issues_count: number
  progress: number
}

export interface SystemHealth {
  component: string
  status: string
  uptime: string
}

export interface RealtimeMetrics {
  active_sessions: number
  requests_per_minute: number
  avg_response_time: number
  error_rate: number
  cpu_usage: number
  memory_usage: number
}

export const dashboardAPI = {
  // 获取KPI卡片数据
  getKPICards: () => api.get('/dashboard/widgets/kpi-cards'),

  // 获取指标趋势
  getMetricsTrend: (metric: string = 'issues', period: string = 'week') =>
    api.get('/dashboard/metrics/trend', { params: { metric, period } }),

  // 获取问题分布饼图
  getIssuesDistribution: () =>
    api.get('/dashboard/chart/issues-distribution'),

  // 获取严重程度分布
  getSeverityDistribution: () =>
    api.get('/dashboard/chart/severity-distribution'),

  // 获取月度趋势
  getMonthlyTrend: () =>
    api.get('/dashboard/chart/monthly-trend'),

  // 获取月度对比
  getComparison: () => api.get('/dashboard/chart/comparison'),

  // 获取问题列表
  getIssuesTable: (params: {
    page?: number
    page_size?: number
    severity?: string
    category?: string
    status?: string
    sort_by?: string
    sort_order?: string
  }) => api.get('/dashboard/table/issues', { params }),

  // 获取审计项目列表
  getAuditsTable: (params: {
    page?: number
    page_size?: number
    status?: string
    audit_type?: string
  }) => api.get('/dashboard/table/audits', { params }),

  // 获取系统健康状态
  getSystemHealth: () =>
    api.get('/dashboard/system/health'),

  // 获取实时指标
  getRealtimeMetrics: () =>
    api.get('/dashboard/system/realtime'),

  // 获取最近活动
  getRecentActivities: (limit: number = 10) =>
    api.get('/dashboard/widgets/recent-activities', { params: { limit } }),

  // 导出数据
  exportData: (dataType: string, format: string = 'csv') =>
    api.get('/dashboard/export/format', { params: { data_type: dataType, format } }),
}

export default dashboardAPI
