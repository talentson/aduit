export interface User {
  id: string
  username: string
  email: string
  role: string
  full_name?: string
  avatar?: string
  phone?: string
  mfa_enabled?: boolean
  last_login?: string
}

export interface AuthState {
  user: User | null
  token: string | null
  isAuthenticated: boolean
}

export interface AuditProject {
  id: string
  name: string
  description?: string
  fiscal_year: number
  lead_auditor: string
  team_members: string[]
  status: 'draft' | 'active' | 'completed' | 'archived'
  created_at: string
  updated_at: string
}

export interface AuditIssue {
  id: string
  title: string
  description: string
  category: string
  severity: 'low' | 'medium' | 'high' | 'critical'
  status: 'pending' | 'confirmed' | 'resolved'
  project_id: string
  confidence: number
  detected_date: string
  audit_target: string
}

export interface Document {
  id: string
  name: string
  type: string
  size: number
  status: 'draft' | 'generated' | 'approved'
  project_id?: string
  project_name?: string
  created_at: string
  versions: DocumentVersion[]
}

export interface DocumentVersion {
  version: number
  created_at: string
  created_by: string
  comment?: string
}

export interface SyncTask {
  id: string
  type: 'import' | 'export'
  file_name: string
  file_type: string
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled'
  progress: number
  total_records?: number
  processed_records?: number
  error_message?: string
  created_at: string
  completed_at?: string
}

export interface SyncStats {
  today_imports: number
  today_exports: number
  success_rate: number
  total_size: number
}

export interface ProjectSyncStatus {
  project_id: string
  project_name: string
  data_sources: DataSourceStatus[]
  overall_progress: number
  last_sync_at?: string
}

export interface DataSourceStatus {
  name: string
  status: 'synced' | 'syncing' | 'failed' | 'pending'
  last_sync_at?: string
  record_count?: number
  total_records?: number
  error_message?: string
}

export interface Knowledge {
  id: string
  title: string
  content: string
  category: string
  tags: string[]
  created_at: string
  updated_at: string
}

export interface BankFlowTransaction {
  id: string
  date: string
  description: string
  amount: number
  category: string
  is_anomaly: boolean
  counterparty?: string
}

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
