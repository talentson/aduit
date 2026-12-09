import api from './client'

export interface WorkbenchCaseBinding {
  project_id: string
  project_name: string
  project_code: string
  root_key: string
  relative_dir: string
  created_by: string
  version: number
  status: string
  description?: string | null
  created_at?: string | null
  updated_at?: string | null
  created?: boolean
}

export interface PreparationField {
  key: string
  label: string
  value_type: 'text' | 'date' | 'month' | 'date_range' | 'month_range' | 'integer' | 'percent' | 'enum'
  required: boolean
  readonly: boolean
  description?: string
  options?: string[]
}

export interface PreparationGroup {
  key: string
  label: string
  description?: string
  fields: PreparationField[]
}

export interface FieldSource {
  kind: 'ledger' | 'card' | 'front_matter' | 'body' | 'derived'
  location: string
}

export interface PreparationIssue {
  field?: string
  code: string
  message: string
  file?: string
}

export interface RecoveryState {
  status?: string
  path?: string
  completed_files?: string[]
  [key: string]: unknown
}

export interface PreparationData {
  values: Record<string, string>
  suggested_values?: Record<string, string>
  suggested_source?: string | null
  sources: Record<string, FieldSource[]>
  groups: PreparationGroup[]
  required_fields: string[]
  version: number
  file_hashes: Record<string, string | null>
  warnings?: PreparationIssue[]
  changed_files?: string[]
  /** 仅 PUT 返回：本次提交但保存后无法从案卷恢复的字段。 */
  unpersisted_fields?: string[]
  recovery?: RecoveryState | null
}

export interface GateFinding {
  level: 'ERROR' | 'WARN'
  code: string
  message: string
  ref: string
  fix: string
  project?: string
  fingerprint: string
}

export interface WarningAcceptance {
  fingerprint: string
  code: string
  reason: string
  actor: string
  accepted_at: string
}

export interface GateResult {
  executed: boolean
  fresh?: boolean
  scope: { project_code: string; stage: '准备'; source: 'db' }
  errors: number
  warnings: number
  findings: GateFinding[]
  report_path: string | null
  report_sha256: string | null
  index_sha256: string | null
  exit_code: number | null
  can_advance: boolean
  acceptances: WarningAcceptance[]
}

export interface RenderedDocument {
  document: string
  md_path: string
  docx_path: string
  size?: number
  sha256?: string
  marker_verified: boolean
  status: 'rendered' | 'unchanged' | 'failed'
  code?: string
  error?: string
}

export interface RenderResult {
  status: 'complete' | 'partial'
  documents: RenderedDocument[]
  md_hashes: Record<string, string>
  changed_files: string[]
}

export interface PreparationPreflightIssue {
  code: string
  original_code?: string | null
  category: string
  severity: 'blocker' | 'warning' | 'notice'
  field: string
  file?: string | null
  message: string
  action: string
  auto_fixable: boolean
  requires_human: boolean
  details?: Record<string, unknown>
}

export interface PreparationPreflightResult {
  mode: 'read_only'
  status: 'ready' | 'ready_with_notices' | 'ready_with_warnings' | 'blocked'
  can_save: boolean
  summary: {
    blocker_count: number
    manual_count: number
    notice_count: number
    auto_fixable_blocker_count: number
  }
  checks: Record<string, unknown>
  blockers: PreparationPreflightIssue[]
  manual: PreparationPreflightIssue[]
  notices: PreparationPreflightIssue[]
  next_action: string
}

export type EvidenceFileStatus =
  | 'present' | 'missing' | 'unregistered' | 'ambiguous'
  | 'unsafe' | 'not_file' | 'unreadable'

export interface EvidenceFileState {
  status: EvidenceFileStatus
  source: 'registered' | 'convention' | 'none'
  path?: string
  candidates?: string[]
  message?: string
}

export interface EvidenceIssueLink {
  id: string
  title: string
  status: 'found' | 'missing'
  item_ids: string[]
  workpaper_id?: string
}

export interface EvidenceItemLink {
  id: string
  name: string
  status: 'found' | 'missing'
  responsible?: string
  completion_status?: string
}

export interface EvidenceRecord {
  row_number: number
  id: string
  name: string
  category: string
  attachment_type: string
  purpose: string
  completeness: string
  relevance: string
  obtained_at: string
  workpaper_id: string
  issue_ids: string[]
  issues: EvidenceIssueLink[]
  items: EvidenceItemLink[]
  file: EvidenceFileState
  values: Record<string, string>
}

export interface EvidenceOverview {
  read_only: true
  stage: string
  ledger_present: boolean
  fields: string[]
  records: EvidenceRecord[]
  summary: {
    total: number
    file_present: number
    file_missing: number
    file_unregistered: number
    file_ambiguous: number
    file_unsafe: number
    file_not_file: number
    file_unreadable: number
    unresolved_issue_links: number
    unresolved_item_links: number
    completeness_missing: number
  }
  warnings: Array<{
    code: string
    message: string
    evidence_id?: string
    issue_id?: string
    item_id?: string
  }>
  empty_code: 'preparation_empty' | 'implementation_empty' | 'ledger_empty' | null
}

export type WorkpaperFormat = 'md' | 'docx' | 'pdf'

export interface WorkpaperFile {
  id: string
  name: string
  path: string
  format: WorkpaperFormat
  workpaper_id: string
  size: number
  modified_at: string
}

export interface WorkpaperIssue {
  id: string
  title: string
  flow_status: string
  rectification_status: string
  evidence_ids: string[]
  review_path: string
}

export interface WorkpaperGroup {
  id: string
  workpaper_id: string
  title: string
  files: WorkpaperFile[]
  issues: WorkpaperIssue[]
  evidence_ids: string[]
  review_paths: string[]
  flow_statuses: string[]
  rectification_statuses: string[]
  registered: boolean
  missing_registered: boolean
  unlinked: boolean
}

export interface WorkpaperOverview {
  read_only: true
  directory: string
  issues_available: boolean
  files: WorkpaperFile[]
  groups: WorkpaperGroup[]
  summary: {
    total_files: number
    markdown_files: number
    docx_files: number
    pdf_files: number
    groups: number
    unlinked_groups: number
    missing_registered: number
  }
  warnings: Array<{ code: string; message: string }>
  empty_code: 'no_supported_files' | null
}

export interface WorkpaperText {
  path: string
  format: 'md' | 'docx'
  text: string
  sha256: string
  layout_preserved: false
  message: string
}

export type MaskedExportStatus = 'pending' | 'approved' | 'rejected'

export interface MaskedExportBatch {
  id: string
  project_id: string
  created_by: string
  source_path: string
  source_sha256: string
  source_size: number
  output_sha256: string
  output_size: number
  format: 'md' | 'txt' | 'csv' | 'docx'
  rule_version: string
  replacement_counts: Record<string, number>
  replacement_total: number
  warnings: Array<{ code: string; message: string }>
  status: MaskedExportStatus
  reviewed_by: string | null
  reviewed_at: string | null
  downloaded_at: string | null
  created_at: string | null
  review_note?: string
}

export interface MaskedExportPreview {
  id: string
  format: string
  text: string
  sha256: string
  status: MaskedExportStatus
  layout_preserved: false
  message: string
}

export interface PreparationErrorData {
  code?: string
  errors?: PreparationIssue[]
  version?: number
  file_hashes?: Record<string, string | null>
  recovery?: RecoveryState | null
}

export const workbenchCaseAPI = {
  enterDrill: (idempotencyKey?: string) =>
    api.post('/workbench-cases/drill/enter', {}, {
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    }),

  getBinding: (projectId: string) =>
    api.get<WorkbenchCaseBinding>(`/workbench-cases/${projectId}/binding`),

  getPreparation: (projectId: string, signal?: AbortSignal) =>
    api.get<PreparationData>(`/workbench-cases/${projectId}/preparation`, { signal }),

  getEvidence: (projectId: string, signal?: AbortSignal) =>
    api.get<EvidenceOverview>(`/workbench-cases/${projectId}/evidence`, { signal }),

  getWorkpapers: (projectId: string, signal?: AbortSignal) =>
    api.get<WorkpaperOverview>(`/workbench-cases/${projectId}/workpapers`, { signal }),

  getWorkpaperText: (projectId: string, path: string, signal?: AbortSignal) =>
    api.get<WorkpaperText>(`/workbench-cases/${projectId}/workpapers/text`, {
      params: { path }, signal, timeout: 120000,
    }),

  getWorkpaperBinary: (projectId: string, path: string, signal?: AbortSignal) =>
    api.get<Blob>(`/workbench-cases/${projectId}/workpapers/binary`, {
      params: { path }, responseType: 'blob', signal, timeout: 120000,
    }),

  downloadWorkpaper: (projectId: string, path: string) =>
    api.get<Blob>(`/workbench-cases/${projectId}/workpapers/download`, {
      params: { path }, responseType: 'blob', timeout: 120000,
    }),

  getMaskedExports: (projectId: string, signal?: AbortSignal) =>
    api.get<{ items: MaskedExportBatch[]; review_warning: string }>(
      `/workbench-cases/${projectId}/masked-exports`, { signal },
    ),

  createMaskedExport: (
    projectId: string,
    body: { source_path: string; extra_terms: string[] },
    idempotencyKey: string,
  ) =>
    api.post<MaskedExportBatch>(`/workbench-cases/${projectId}/masked-exports`, body, {
      headers: { 'Idempotency-Key': idempotencyKey }, timeout: 120000,
    }),

  reviewMaskedExport: (
    projectId: string,
    exportId: string,
    body: { decision: 'approved' | 'rejected'; note: string; confirmation_checked: boolean },
  ) =>
    api.post<MaskedExportBatch>(`/workbench-cases/${projectId}/masked-exports/${exportId}/review`, body),

  getMaskedExportPreview: (projectId: string, exportId: string, signal?: AbortSignal) =>
    api.get<MaskedExportPreview>(
      `/workbench-cases/${projectId}/masked-exports/${exportId}/preview`, { signal },
    ),

  downloadMaskedExport: (projectId: string, exportId: string) =>
    api.get<Blob>(`/workbench-cases/${projectId}/masked-exports/${exportId}/download`, {
      responseType: 'blob', timeout: 120000,
    }),

  preflightPreparation: (
    projectId: string,
    body: {
      values: Record<string, string>
      base_hashes: Record<string, string | null>
    },
  ) =>
    api.post<PreparationPreflightResult>(
      `/workbench-cases/${projectId}/preparation/preflight`, body, { timeout: 120000 },
    ),

  savePreparation: (
    projectId: string,
    body: {
      values: Record<string, string>
      expected_version: number
      base_hashes: Record<string, string | null>
    },
    options: { idempotencyKey: string },
  ) =>
    api.put<PreparationData>(`/workbench-cases/${projectId}/preparation`, body, {
      headers: { 'Idempotency-Key': options.idempotencyKey },
      timeout: 120000,
    }),

  renderPreparationDocuments: (
    projectId: string, mdHashes: Record<string, string | null>, only?: string,
  ) =>
    api.post<RenderResult>(`/workbench-cases/${projectId}/prepare/documents/render`, {
      expected_md_hashes: mdHashes,
      ...(only ? { only } : {}),
    }, { timeout: 120000 }),

  runPreparationGates: (projectId: string) =>
    api.post<GateResult>(`/workbench-cases/${projectId}/prepare/gates/run`, {}, { timeout: 120000 }),

  getLatestGate: (projectId: string) =>
    api.get<GateResult>(`/workbench-cases/${projectId}/prepare/gates/latest`),

  acceptWarning: (projectId: string, fingerprint: string, reason: string) =>
    api.post<{ acceptance: WarningAcceptance; gate: GateResult }>(
      `/workbench-cases/${projectId}/prepare/warnings/accept`,
      { fingerprint, reason },
    ),

  downloadPreparationDocument: (projectId: string, path: string) =>
    api.get<Blob>(`/workbench-cases/${projectId}/prepare/documents/download`, {
      params: { path },
      responseType: 'blob',
      timeout: 120000,
    }),

  downloadPreparationMarkdown: (projectId: string, path: string) =>
    api.get<Blob>(`/workbench-cases/${projectId}/prepare/documents/source`, {
      params: { path },
      responseType: 'blob',
      timeout: 120000,
    }),

  inspectPreparationDocument: (projectId: string, path: string) =>
    api.get<{ path: string; sha256: string; marker_verified: boolean; text: string }>(
      `/workbench-cases/${projectId}/prepare/documents/text`, { params: { path } },
    ),
}
