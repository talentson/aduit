import api from './client'

export interface CaseItem {
  case_id: string
  title: string
  domain: string
  severity: string
  summary: string
  description: string
  findings: string[]
  regulations: string[]
  amount: number
  year: number
  region: string
  tags: string[]
  remediation: string
  lessons: string
  references: string[]
}

export interface CaseSearchResponse {
  total: number
  results: CaseItem[]
  query: string
  took_ms: number
}

export const casesAPI = {
  list: (params?: { q?: string; domain?: string; severity?: string; limit?: number; year?: number }) =>
    api.get<CaseSearchResponse>('/cases/', { params }),

  get: (caseId: string) =>
    api.get<CaseItem>(`/cases/${caseId}`),

  getSimilar: (caseId: string, limit?: number) =>
    api.get(`/cases/similar/${caseId}`, { params: { limit } }),

  getStats: () =>
    api.get('/cases/stats'),

  getRemediation: (caseId: string, context?: string, style?: string) =>
    api.post(`/cases/${caseId}/remediation`, { context: context || '', style: style || 'concise' }),
}

export interface DomainRule {
  code: string
  name: string
  domain: string
  severity: string
  pattern: string
  regulation: string
  description: string
  remediation: string
}

export interface RuleListResponse {
  total: number
  rules: DomainRule[]
}

export const rulesAPI = {
  list: (params?: { domain?: string; severity?: string }) =>
    api.get<RuleListResponse>('/rules/', { params }),

  get: (code: string) =>
    api.get<DomainRule>(`/rules/${code}`),

  getStats: () =>
    api.get('/rules/stats'),

  match: (text: string, domain?: string, severity?: string) =>
    api.post('/rules/match', { text, domain, severity }),
}
