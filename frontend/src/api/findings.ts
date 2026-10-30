import api from './client'

/** `GET /api/v1/findings` 的一行（投影见 `app/api/findings.py:_serialize`，字段名与后端一致）。 */
export interface AuditFindingRow {
  id: string
  project_id: string | null
  module: string
  kind: string
  title: string
  severity: string
  source: string | null
  llm_provider: string | null
  reviewed: boolean
  reviewed_by: string | null
  reviewed_at: string | null
  created_by: string | null
  created_at: string | null
  detail: Record<string, unknown>
}

export interface AuditFindingListResult {
  items: AuditFindingRow[]
  total: number
}

/**
 * 审计结论 API — 对应后端 /api/v1/findings（`app/api/findings.py`）。
 *
 * 首页「审计问题列表」是这组接口的第一个前端消费者：以前那张表渲染的是
 * 由 `summary.evidences.pending` 现造的假行，现在只渲染这里回来的行。
 * `limit` 上限 500（后端 `Query(100, ge=1, le=500)`），传更大的值会被 422 挡回来。
 */
export const findingsAPI = {
  /** 已落库的审计结论（新→旧）。默认后端会排除 `detection_run` 信封行。 */
  list: (params?: {
    limit?: number
    project_id?: string
    module?: string
    kind?: string
    include_runs?: boolean
    signal?: AbortSignal
  }): Promise<AuditFindingListResult> =>
    api.get('/findings', {
      params: {
        limit: params?.limit ?? 10,
        ...(params?.project_id ? { project_id: params.project_id } : {}),
        ...(params?.module ? { module: params.module } : {}),
        ...(params?.kind ? { kind: params.kind } : {}),
        ...(params?.include_runs ? { include_runs: true } : {}),
        ...(params?.signal ? { signal: params.signal } : {}),
      },
    }),
}
