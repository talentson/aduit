export interface ApiResponse<T = unknown> {
  code?: number
  message?: string
  success?: boolean
  data?: T
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export type APIResponse<T = unknown> = ApiResponse<T>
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
  snippet?: string
  source?: string
}
export interface AIChatRequest {
  message: string
  context?: string[]
}
export interface AIChatResponse {
  role: string
  content: string
}