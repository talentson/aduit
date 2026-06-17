import api from './client'
import type { KnowledgeSearchResult, KnowledgeItem } from '../types'

/** 知识库 API — 对应后端 /knowledge 路由 */
export const knowledgeAPI = {
  /**
   * 搜索知识库 — 对应 GET /knowledge/regulations|issues|cases?keyword=&top_k=
   * 后端搜索端点为 GET 请求（regulations/issues/cases），前端统一封装为 search
   * 支持 fallback: 向量搜索失败时自动回退到关键词搜索
   */
  search: (data: { keyword: string; limit?: number; category?: string | null } | string, opts?: { signal?: AbortSignal } | number) => {
    // 兼容字符串参数调用
    const keyword = typeof data === 'string' ? data : data.keyword
    const limit = typeof data === 'string'
      ? (typeof opts === 'number' ? opts : 10)
      : (data.limit ?? 10)
    const category = typeof data === 'string' ? null : data.category
    const signalOpts = typeof opts === 'object' ? opts : undefined

    // 根据分类选择对应的后端搜索端点，默认用 /knowledge/issues
    const endpoint = category === '法规' || category === '法律法规'
      ? '/knowledge/regulations'
      : category === '审计案例' || category === '典型案例'
        ? '/knowledge/cases'
        : '/knowledge/issues'

    // 主搜索: 向量+关键词混合搜索
    const searchPromise = api.get<{ total: number; results: KnowledgeSearchResult[] }>(endpoint, {
      params: { keyword, top_k: limit, category: category || undefined },
      ...(signalOpts?.signal ? { signal: signalOpts.signal } : {}),
    })

    // fallback: 如果主搜索失败，回退到 /knowledge/issues 关键词搜索
    return searchPromise.catch(async (primaryError) => {
      console.warn('[知识库] 向量搜索失败，回退到关键词搜索:', primaryError)
      // 如果主端点就是 issues，则不再重试
      if (endpoint === '/knowledge/issues') {
        throw primaryError
      }
      try {
        return await api.get<{ total: number; results: KnowledgeSearchResult[] }>('/knowledge/issues', {
          params: { keyword, top_k: limit },
          ...(signalOpts?.signal ? { signal: signalOpts.signal } : {}),
        })
      } catch {
        throw primaryError
      }
    })
  },

  /** 获取知识库条目列表（分页）— 对应 GET /knowledge/items?page=&page_size=&category= */
  listItems: (params?: { page?: number; page_size?: number; category?: string; signal?: AbortSignal }) =>
    api.get<KnowledgeItem[]>('/knowledge/items', {
      params: { page: params?.page ?? 1, page_size: params?.page_size ?? 20, category: params?.category || undefined },
      ...(params?.signal ? { signal: params.signal } : {}),
    }),

  /** 创建知识库条目 — 对应 POST /knowledge/items */
  create: (data: { title: string; content: string; category: string }, opts?: { signal?: AbortSignal }) =>
    api.post<KnowledgeItem>('/knowledge/items', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取知识库条目详情 — 对应 GET /knowledge/items/{id} */
  getItem: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get<KnowledgeItem>(`/knowledge/items/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 更新知识库条目 — 对应 PUT /knowledge/items/{id} */
  updateItem: (id: string, data: { title?: string; content?: string; category?: string }, opts?: { signal?: AbortSignal }) =>
    api.put<KnowledgeItem>(`/knowledge/items/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),

  /** 删除知识库条目 — 对应 DELETE /knowledge/items/{id} */
  deleteItem: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete<void>(`/knowledge/items/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取知识库分类统计 — 对应 GET /knowledge/categories */
  getStats: (opts?: { signal?: AbortSignal }) =>
    api.get<Record<string, unknown>>('/knowledge/categories', opts),

  /** 获取知识库列表（兼容旧调用）— 内部调用 listItems */
  getList: (params: { limit?: number; category?: string | undefined }, opts?: { signal?: AbortSignal }) =>
    api.get<{ items?: KnowledgeItem[] }>('/knowledge/items', {
      params: { page_size: params.limit ?? 100, category: params.category || undefined },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 删除（兼容旧调用）— 内部调用 deleteItem */
  delete: (id: string, opts?: { signal?: AbortSignal }) =>
    api.delete<void>(`/knowledge/items/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 更新（兼容旧调用）— 内部调用 updateItem */
  update: (id: string, data: Record<string, unknown>, opts?: { signal?: AbortSignal }) =>
    api.put<KnowledgeItem>(`/knowledge/items/${id}`, data, opts?.signal ? { signal: opts.signal } : {}),

  /** 导入（兼容旧调用）— 内部调用 create */
  import: (data: { title: string; content: string; category: string }, opts?: { signal?: AbortSignal }) =>
    api.post<KnowledgeItem>('/knowledge/items', data, opts?.signal ? { signal: opts.signal } : {}),
}

/** 知识图谱 API — 对应后端 /graph 路由（预留） */
export const knowledgeGraphAPI = {
  getNodes: (opts?: { signal?: AbortSignal }) =>
    api.get('/graph/nodes', opts),

  getEdges: (opts?: { signal?: AbortSignal }) =>
    api.get('/graph/edges', opts),

  search: (query: string, opts?: { signal?: AbortSignal }) =>
    api.get('/graph/search', { params: { query }, ...(opts?.signal ? { signal: opts.signal } : {}) }),

  getNodeDetail: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get(`/graph/nodes/${id}`, opts?.signal ? { signal: opts.signal } : {}),
}
