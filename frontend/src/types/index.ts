export interface User {
  id: string
  username: string
  role: string
  email?: string
  full_name?: string
  phone?: string
  mfa_enabled?: boolean
  last_login?: string
}

export interface AuthState {
  user: User | null
  token: string | null
  refreshToken: string | null
  tokenExpiresAt: number | null
  isAuthenticated: boolean
}

export interface LoginRequest {
  username: string
  password: string
}

export interface LoginResponse {
  access_token: string
  refresh_token: string
  token_type: string
  user: User
}

export interface RegisterRequest {
  username: string
  email: string
  password: string
}

export interface AuditProject {
  id: string
  name: string
  description: string
  status: ProjectStatus
  workflow_stage: string | null
  document_count: number
  evidence_count: number
  created_at: string | null
}

export type ProjectStatus = 'draft' | 'in_progress' | 'completed' | 'archived'

export interface CreateProjectRequest {
  name: string
  description: string
}

export interface Document {
  id: string
  filename: string
  name?: string
  content_type: string
  file_size: number
  extracted_text: string | null
  uploaded_at: string
  created_at: string
  project_id: string
  status?: string
}

export interface Evidence {
  id: string
  issue_title: string
  issue_description?: string
  issue?: string
  regulation_basis?: string | null
  amount?: number | null
  status: EvidenceStatus
  created_at: string
  updated_at?: string
  project_id: string
  document_id?: string
  evidence_content?: string
  source_file?: string
  file_path?: string
}

export type EvidenceStatus = 'draft' | 'confirmed' | 'rejected'

export interface KnowledgeItem {
  id: string
  title: string
  content: string
  category: string
  tags?: string[]
  vector_id: string | null
  version: number
  created_at: string
  updated_at: string
}

export interface SearchRequest {
  keyword: string
  limit: number
  category: string | null
}

export interface RAGRequest {
  question: string
  context_limit: number
}

export interface ImportRequest {
  title: string
  content: string
  category: string
}

export interface AuditIssue {
  issue: string
  amount: number
  regulation_basis: string
  severity: 'high' | 'medium' | 'low'
  related_regulations?: RegulationRef[]
}

export interface RegulationRef {
  title: string
  content: string
  score: number
}

export interface AnalysisRequest {
  document_text: string
  verify_regulations: boolean
}

export interface AnalysisResponse {
  issues: AuditIssue[]
  summary: string
  raw?: boolean
}

export interface AuditReport {
  id: string
  title: string
  content: string
  status: 'draft' | 'published'
  project_id: string
  created_at: string
}

export interface GenerateReportRequest {
  project_id: string
  project_name: string
  findings: AuditIssue[]
}

export interface HealthStatus {
  status: string
  version: string
}

export interface LLMProviderHealth {
  status: 'healthy' | 'degraded' | 'dead' | 'disabled'
  failures: number
}

export interface LLMHealthResponse {
  providers: {
    ollama: LLMProviderHealth
    deepseek: LLMProviderHealth
  }
}

export type SyncStateValue = 'pending' | 'syncing' | 'completed' | 'failed'

export interface DataSourceStatus {
  id: string
  name: string
  status: 'connected' | 'disconnected' | 'error'
  lastSync: string | null
  last_sync_at: string | null
  record_count: number
  total_records: number
  error_message: string | null
}

export interface SyncTask {
  id: string
  name: string
  source: string
  direction: 'import' | 'export'
  status: 'pending' | 'processing' | 'syncing' | 'completed' | 'failed'
  progress: number
  lastSync: string | null
  target: string
  created_at: string
  file_name: string
  file_type: string
  total_records: number
  processed_records: number
  error_message: string | null
}

export interface SyncStats {
  total: number
  completed: number
  failed: number
  pending: number
  success_rate: number
  today_imports: number
  today_exports: number
  total_size?: number
}

export interface ProjectSyncStatus {
  project_id: string
  project_name: string
  data_sources: DataSourceStatus[]
  overall_progress: number
  last_sync_at?: string | null
}

export type {
  APIResponse,
  PaginatedResponse,
  APIError,
  KnowledgeSearchResult,
  AIChatRequest,
  AIChatResponse,
} from './api'

export interface CaseCategory {
  id: string
  name: string
  description?: string
  created_at?: string
}

export interface CreateCaseCategoryRequest {
  name: string
  description?: string
}

export interface UpdateCaseCategoryRequest {
  name?: string
  description?: string
}

export interface Material {
  id: string
  name: string
  file_path?: string
  project_id?: string
  created_at?: string
}

export interface CreateMaterialRequest {
  name?: string
  title?: string
  project_id?: string
  data?: Record<string, unknown>
}

export interface UpdateMaterialRequest {
  name?: string
  title?: string
  data?: Record<string, unknown>
}

export interface CreateRectificationRequest {
  issue_id?: string
  title?: string
  action?: string
  responsible?: string
  deadline?: string
  data?: Record<string, unknown>
}

export interface UpdateRectificationRequest {
  action?: string
  responsible?: string
  deadline?: string
  status?: string
  data?: Record<string, unknown>
}

export interface CreateSyncTaskRequest {
  name?: string
  title?: string
  source?: string
  direction?: 'import' | 'export'
  target?: string
  status?: string
  file_name?: string
  file_type?: string
  data?: unknown
}

export interface UpdateSyncTaskRequest {
  name?: string
  title?: string
  status?: string
  data?: unknown
}

export interface NotificationSettings {
  email_notifications: boolean
  push_notifications: boolean
  task_reminders: boolean
  report_notifications: boolean
}

export interface UpdateNotificationSettingsRequest {
  email_notifications?: boolean
  push_notifications?: boolean
  task_reminders?: boolean
  report_notifications?: boolean
}

export interface SystemSettings {
  default_audit_type: string
  max_upload_size: number
  session_timeout: number
  llm_provider: string
}

export interface UpdateSystemSettingsRequest {
  default_audit_type?: string
  max_upload_size?: number
  session_timeout?: number
  llm_provider?: string
}

export interface RuleEvaluationResult {
  results: RuleEvaluationItem[]
  summary: string
}

export interface RuleEvaluationItem {
  rule_id: string
  rule_name: string
  passed: boolean
  details: string
}

export interface KPICard {
  id: string
  title: string
  value: number | string
  icon?: string
  trend?: 'up' | 'down'
  change?: number
}

export interface PieChartData {
  name: string
  value: number
  percentage?: number
}

export interface ChartData {
  labels: string[]
  values: number[]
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

export interface BankFlowTransaction {
  id: string
  date: string
  description: string
  amount: number
  category: string
  is_anomaly: boolean
}

export type Knowledge = KnowledgeItem

export interface DashboardKPICardsResponse {
  success: boolean
  cards: KPICard[]
}

export interface DashboardIssuesDistributionResponse {
  success: boolean
  data: PieChartData[]
}

export interface DashboardMonthlyTrendResponse {
  success: boolean
  data: ChartData
}

export interface DashboardIssuesTableResponse {
  success: boolean
  data: Issue[]
  pagination?: { total: number }
}

export interface DashboardSystemHealthResponse {
  success: boolean
  components: Array<{ component: string; status: string; uptime: string }>
}

export interface DashboardRealtimeMetricsResponse {
  success: boolean
  data: Record<string, number>
}

export interface DashboardRecentActivitiesResponse {
  success: boolean
  activities: Array<{ description: string; user: string; timestamp: string; type: string }>
}

export interface DashboardExportResponse {
  success: boolean
}

export interface WebSearchResponse {
  results?: Array<{
    id: string
    title: string
    url: string
    snippet: string
    source: string
    score?: number
  }>
  ai_answer?: string
  answer?: string
}

export interface SystemSettingsResponse {
  settings?: SystemSettings
  notifications?: NotificationSettings
}

export interface SystemHealthResponse {
  version?: string
  uptime?: string
  total_users?: number
  active_projects?: number
  providers?: Record<string, LLMProviderHealth>
}

export interface EvidenceChainResponse {
  chains?: Array<{
    nodes: Array<{
      id: string
      title: string
      type: string
      status: string
      depth: number
      created_at: string
      label?: string
      verified?: boolean
    }>
    edges: Array<{
      source: string
      target: string
      relation: string
      strength: number
      label?: string
    }>
    root_id: string
  }>
  nodes?: Array<{
    id: string
    title: string
    type: string
    status: string
    depth: number
    created_at: string
    label?: string
    verified?: boolean
  }>
}

export interface ComprehensiveReviewResponse {
  overall_score: number
  compliance_rate: number
  collusion_risk_score: number
  overall_result: string
  compliance_summary: string
  collusion_summary: string
  recommendation: string
}

export interface ReportsListResponse {
  data?: AuditReport[]
}