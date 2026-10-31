export interface User {
  id: string
  username: string
  role: string
  email?: string | null
  is_active?: boolean
  created_at?: string | null
  full_name?: string
  phone?: string
  mfa_enabled?: boolean
  last_login?: string | null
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

export interface LoginSuccessResponse {
  access_token: string
  refresh_token: string
  token_type?: string
  mfa_required: false
  user: User
}

export interface MFARequiredResponse {
  mfa_required: true
  mfa_token: string
  user: User
}

export type LoginResponse = LoginSuccessResponse | MFARequiredResponse

export interface RegisterRequest {
  username: string
  email: string
  password: string
}

export interface AuditProject {
  id: string
  name: string
  description: string
  status: string
  workflow_stage?: string | null
  document_count: number
  evidence_count: number
  issue_count?: number
  created_by?: string | null
  created_at: string | null
  updated_at?: string | null
  // 审计类型与规划元数据（新建项目-类型自动识别 + 标准资料/成果目录规划）
  audit_type?: string | null
  audit_object?: string | null
  audit_period?: string | null
  audit_scope?: string | null
  folder_plan?: AuditFolderPlan | null
  setup?: {
    classification?: AuditTypeClassification
    scaffold_dirs?: number
    readme?: string
  } | null
}

export type ProjectStatus = 'draft' | 'in_progress' | 'completed' | 'archived'

/** 审计类型识别结果 */
export interface AuditTypeClassification {
  type_key: string
  type_name: string
  /**
   * 关键词**权重份额**（`app/services/project_setup.py:323`：`best_score / total`），不是概率，
   * 也没有任何精度实测支撑。LLM 覆盖类型时为 `null` —— 那个份额是给旧胜者算的，贴在结论上就是张冠李戴。
   * 展示层因此不再把它印成「可信度 %」。
   */
  confidence: number | null
  reasons: string[]
  candidates: { type_key: string; type_name: string; score: number }[]
  /** 后端只在 `use_llm=True` 且模型给了结果时带上（`project_setup.py:344`） */
  llm_reasons?: string[]
  method: string
}

/** 标准资料/成果目录规划 */
export interface AuditFolderSpec {
  code: string
  name: string
  group: string
  purpose: string
  doc_categories: string[]
  dir: string
}

export interface AuditFolderPlan {
  type_key: string
  type_name: string
  description: string
  plan_template_key: string
  material_folders: AuditFolderSpec[]
  result_folders: AuditFolderSpec[]
  checklist: { folder: string; category: string }[]
  naming_rules: string[]
}

/** 审计类型可选项（与后端 AUDIT_TYPE_REGISTRY 对齐） */
export const AUDIT_TYPE_OPTIONS: { key: string; name: string }[] = [
  { key: 'budget', name: '预算执行及决算草案审计' },
  { key: 'construction', name: '建设项目审计' },
  { key: 'special_fund', name: '专项资金审计' },
  { key: 'economic_responsibility', name: '经济责任审计' },
  { key: 'fiscal', name: '财政审计（综合）' },
  { key: 'enterprise', name: '企业审计' },
  { key: 'general', name: '通用审计' },
]

export interface CreateProjectRequest {
  name: string
  description: string
  audit_type?: string | null
  audit_object?: string | null
  audit_period?: string | null
  audit_scope?: string | null
  auto_scaffold?: boolean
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
  project_id: string
  issue: string
  basic_situation?: string | null
  regulation_basis?: string | null
  amount?: number | null
  severity?: string | null
  source_doc?: string | null
  status: string
  rejection_reason?: string | null
  created_at: string
  issue_title?: string
  issue_description?: string
  updated_at?: string
  document_id?: string
  evidence_content?: string
  source_file?: string
  file_path?: string
}

export type EvidenceStatus = 'draft' | 'pending' | 'confirmed' | 'rejected' | 'high_priority'

export interface KnowledgeItem {
  id: string
  title: string
  content: string
  category: string
  tags?: string[]
  source?: string
  vector_id?: string | null
  version?: number
  created_at?: string | null
  updated_at?: string | null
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
  in_app_notifications: boolean
  audit_task_assigned: boolean
  audit_task_completed: boolean
  evidence_created: boolean
  report_generated: boolean
  workpaper_reviewed: boolean
  system_maintenance: boolean
}

export interface UpdateNotificationSettingsRequest {
  email_notifications?: boolean
  in_app_notifications?: boolean
  audit_task_assigned?: boolean
  audit_task_completed?: boolean
  evidence_created?: boolean
  report_generated?: boolean
  workpaper_reviewed?: boolean
  system_maintenance?: boolean
}

export interface SystemSettings {
  theme: string
  language: string
  timezone: string
  date_format: string
  page_size: number
  auto_save_draft: boolean
  show_tutorial: boolean
}

export interface UpdateSystemSettingsRequest {
  theme?: string
  language?: string
  timezone?: string
  date_format?: string
  page_size?: number
  auto_save_draft?: boolean
  show_tutorial?: boolean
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

/**
 * 首页「审计问题列表」的一行。字段与 `GET /api/v1/findings` 的投影对得上
 * （`app/api/findings.py:_serialize`）—— 以前这里还带一个 `confidence: number`，
 * 而后端**没有**任何叫置信度的列：那一列是渲染层用 `Math.random()` 造的，所以删字段而不是补来源。
 * `audit_target` 同理被删：结论行里有 `project_id`，没有"被审计单位"。
 */
export interface Issue {
  id: string
  title: string
  /** 后端 `kind`（如 collusion / compliance） */
  category: string
  /** 后端 `severity` 已归一化成 high/medium/low，展示层翻成 重大/重要/一般 */
  severity: string
  /** 由 `reviewed` 翻成 待复核 / 已复核；库里只有这个布尔，没有更细的状态 */
  status: string
  module: string
  project_id: string | null
  /** 后端 `created_at` —— 真实检出时间 */
  detected_date: string
}

export interface BankFlowTransaction {
  id: string
  date: string
  description: string
  counterparty?: string
  counterparty_account?: string
  amount: number
  debit?: number
  credit?: number
  balance?: number
  direction?: string
  category?: string
  is_anomaly: boolean
  anomaly_type?: string
  anomaly_severity?: string
  anomaly_title?: string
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

/**
 * 首页「系统健康状态」的一行。`status` 只允许三种说法，`unknown` 是给"没有探测器"用的：
 * 以前这里只有 healthy/warning 两档，于是"LLM 配了但没探过"被归进 healthy。
 * `detail` 取代 `uptime`：三行里一行是进程运行秒数、一行是提供方名字、一行是命中计数，
 * 但渲染层给它们统一加了「运行时间:」前缀（实测印出 `运行时间: deepseek`）。
 */
export interface DashboardSystemHealthResponse {
  success: boolean
  components: Array<{ component: string; status: 'healthy' | 'degraded' | 'unknown'; detail: string }>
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
