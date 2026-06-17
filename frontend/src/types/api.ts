export interface ApiResponse<T = any> {
  code?: number
  message?: string
  success?: boolean
  data?: T
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export type APIResponse<T = any> = ApiResponse<T>
export type APIError = {
  code: string
  message: string
  details?: unknown
}
export interface KnowledgeSearchResult {
  id: string
  title: string
  content: string
  score: number
  category?: string
}
export interface AIChatRequest {
  message: string
  context?: string[]
}
export interface AIChatResponse {
  reply: string
  answer?: string
  sources?: string[]
}