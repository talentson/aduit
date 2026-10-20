import api from './client'
import type { AxiosProgressEvent } from 'axios'
import type { KnowledgeSearchResult, KnowledgeItem } from '../types'
import type { PaginatedResponse } from '../types/api'

/** 知识库 API — 对应后端 /knowledge 路由 */
export const knowledgeAPI = {
  /**
   * 搜索知识库 — 对应后端 GET /knowledge/search?query=&category=&top_k=
   * R151: 修复路径和参数名不匹配问题。
   *   - 后端: GET /knowledge/search?query={keyword}&category={category}&top_k={limit}
   *   - 前端原错误: GET /knowledge/issues?keyword=... (端点不存在,参数名错误)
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

    // 统一使用后端实际的搜索端点 GET /knowledge/search
    // 参数名使用后端期望的: query (keyword), category, top_k
    return api.get<{ total: number; results: KnowledgeSearchResult[] }>('/knowledge/search', {
      params: { query: keyword, category: category || undefined, top_k: limit },
      ...(signalOpts?.signal ? { signal: signalOpts.signal } : {}),
    })
  },

  /** 获取知识库条目列表（分页）— 对应 GET /knowledge/items?page=&page_size=&category= */
  listItems: (params?: { page?: number; page_size?: number; category?: string; signal?: AbortSignal }) =>
    api.get<PaginatedResponse<KnowledgeItem>>('/knowledge/items', {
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

  /** 智能问答 — POST /knowledge/qa */
  ask: (data: {
    question: string
    category?: string | null
    top_k?: number
    use_web?: boolean
    auto_web?: boolean
  }, opts?: { signal?: AbortSignal }) =>
    api.post<{
      answer: string
      sources: Array<{ id: string; title: string; snippet: string; score: number; category: string; url?: string; source_type?: string }>
      web_sources?: Array<{ id: string; title: string; snippet: string; score: number; category?: string; url: string; source_type: string }>
      intent?: string
      entity?: string
      confidence?: number
      graph_answer?: string
      took_ms?: number
      used_llm?: boolean
      web_used?: boolean
    }>('/knowledge/qa', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 独立网络搜索 — POST /knowledge/web-search */
  webSearch: (data: { query: string; top_k?: number }, opts?: { signal?: AbortSignal }) =>
    api.post<{
      query: string
      results: Array<{ title: string; url: string; snippet: string }>
      took_ms?: number
      from_cache?: boolean
      error?: string
    }>('/knowledge/web-search', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 批量上传文件 — POST /knowledge/upload (multipart/form-data)
   *  支持文件夹上传：传入 folderPath 参数，或文件名中包含 webkitRelativePath 路径
   */
  uploadFiles: (files: File[], category?: string, opts?: { signal?: AbortSignal; onProgress?: (pct: number) => void; folderPath?: string }) => {
    const fd = new FormData()
    files.forEach(f => fd.append('files', f))
    if (category) fd.append('category', category)
    if (opts?.folderPath) fd.append('folder_path', opts.folderPath)
    return api.post<{ created: number; skipped: number; errors: string[]; total: number; items: Array<{ filename: string; status: string; category: string; reason?: string }> }>(
      '/knowledge/upload', fd,
      {
        ...(opts?.signal ? { signal: opts.signal } : {}),
        headers: { 'Content-Type': 'multipart/form-data' },
        ...(opts?.onProgress ? { onUploadProgress: (e: AxiosProgressEvent) => {
          if (e.total) opts.onProgress!(Math.round((e.loaded * 100) / e.total))
        } } : {}),
      },
    )
  },

  /** 重建向量索引 — POST /knowledge/reindex
   *
   *  N67(a) 收口：字段逐条对齐后端 `app/api/knowledge.py:1113-1120` 的
   *  `api_success(data={**counts, "indexed": counts["written"], "status": status})`。
   *  `counts` 是 `sync_all_vectors()` 交出的四个真值
   *  `{requested, written, collection_count, mismatch}`；此前这里只写
   *  `{indexed, status}`，于是**"核对没通过"这件事在类型上是隐形的** ——
   *  `mismatch`/`collection_count` 读不到，前端只能看见一个漂亮的数字。
   *  - `status` 取值集合见 `app/services/knowledge_service.py:80-108` 的
   *    `reindex_status()`：`unverified`(collection_count < 0，条数根本读不出来) /
   *    `empty`(requested == 0，这轮没建任何东西) / `mismatch`(对不上或部分写成) /
   *    `ok`(requested > 0 且四个数自洽)。**2xx 只会出现 `ok` 与 `empty`**：
   *    `mismatch > 0 or collection_count < 0` 在 `:1093` 就改走 503 了，
   *    这里把四档都写进联合类型是为了"读得懂这一轮算什么"，不是声称 200 会回 mismatch。
   *  - `empty` ≠ 索引可用：库里 0 条时四个数全 0、HTTP 200，"没东西可建"不是验收通过。
   *  - 503 走 Phase 2 的 `unavailable` 信封（`app/core/errors.py:55` →
   *    `app/api/error_handler.py:155-159` 的 `_format_response`）：
   *    `{code:"service_unavailable", message, data, request_id}`，其中
   *    `data` = `{service:"vector_store", requested, written, collection_count, mismatch, status}`
   *    —— 同一份四个数，只是状态码不给绿；`client.ts` 的响应拦截器把它挂到
   *    抛出的 `err.data` 上，所以要读"没核对上"得在 catch 里取，不是成功分支。
   *  - `collection_count < 0` 的含义是"读不出来"(-1)，**不是**"空的"；
   *    `indexed` 是 `written` 的同义别名（后端为兼容既有脚本/ curl 保留），别当第五个度量。
   */
  reindex: (opts?: { signal?: AbortSignal }) =>
    api.post<{
      /** 这一轮打算写几条 */
      requested: number
      /** 存储实际收下几条 */
      written: number
      /** collection 里的条数；-1 = 读不出来（索引是坏的，不是空的） */
      collection_count: number
      /** 对不上的条数，> 0 时后端直接 503 */
      mismatch: number
      /** `written` 的同义别名，见上方注释 */
      indexed: number
      status: 'ok' | 'empty' | 'mismatch' | 'unverified'
    }>('/knowledge/reindex', {}, opts?.signal ? { signal: opts.signal } : {}),

  /** 初始化状态 — GET /knowledge/init-status */
  initStatus: (opts?: { signal?: AbortSignal }) =>
    api.get<{
      initialized: boolean
      total_items: number
      categories: Record<string, number>
      vector_status: string
      semantic_embedding: boolean
      bm25_ready: boolean
      graph_stats: { entities: number; relations: number }
      errors: string[]
    }>('/knowledge/init-status', opts?.signal ? { signal: opts.signal } : {}),
}

/** 知识图谱 API — 对应后端 /graph 路由
 *
 * 后端端点:
 *   GET  /graph/graph-data         获取完整图谱(nodes+edges)用于可视化
 *   GET  /graph/entities           列出实体(支持 type 过滤)
 *   GET  /graph/entities/{id}      获取实体详情
 *   POST /graph/entities           添加实体
 *   POST /graph/relations          添加关系
 *   GET  /graph/relations          列出全部关系
 *   GET  /graph/entities/{id}/relations  列出实体关系
 *   GET  /graph/entities/{id}/related     列出关联实体
 *   GET  /graph/path               最短路径
 *   POST /graph/qa                 图谱问答
 *   POST /graph/build/from-knowledge-base  从知识库构建图谱
 *   GET  /graph/stats              统计
 */
export interface GraphNode {
  id: string
  name: string
  type: string
  description?: string
  aliases?: string[]
  attributes?: Record<string, string>
  source?: string
}

export interface GraphEdge {
  src: string
  dst: string
  type: string
  weight?: number
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  stats: { entities: number; relations: number; types: number; orphan_entities: number }
}

export const knowledgeGraphAPI = {
  /** 获取完整图谱数据(对应 GET /graph/graph-data) */
  getGraph: (opts?: { signal?: AbortSignal; type?: string; relation_type?: string }): Promise<GraphData> =>
    api.get('/graph/graph-data', {
      params: {
        ...(opts?.type ? { type: opts.type } : {}),
        ...(opts?.relation_type ? { relation_type: opts.relation_type } : {}),
      },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 列出实体(对应 GET /graph/entities) */
  getNodes: (params?: { type?: string; limit?: number }, opts?: { signal?: AbortSignal }) =>
    api.get<{ items: GraphNode[]; total: number }>('/graph/entities', {
      params: { type: params?.type, limit: params?.limit ?? 100 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 列出关系(对应 GET /graph/relations) */
  getEdges: (params?: { limit?: number }, opts?: { signal?: AbortSignal }) =>
    api.get<{ items: GraphEdge[]; total: number }>('/graph/relations', {
      params: { limit: params?.limit ?? 500 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 图谱搜索/问答 — POST /graph/qa */
  search: async (query: string, opts?: { signal?: AbortSignal }): Promise<{ nodes: GraphNode[]; edges: GraphEdge[]; answer?: string }> => {
    const resp = await api.post<{ entities?: GraphNode[]; answer?: string }>('/graph/qa', { question: query }, opts?.signal ? { signal: opts.signal } : {})
    return {
      nodes: resp?.entities || [],
      edges: [],
      answer: resp?.answer,
    }
  },

  /** 获取实体详情(对应 GET /graph/entities/{id}) */
  getNodeDetail: (id: string, opts?: { signal?: AbortSignal }) =>
    api.get<GraphNode>(`/graph/entities/${id}`, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取实体关系列表(对应 GET /graph/entities/{id}/relations) */
  getNodeRelations: (id: string, opts?: { signal?: AbortSignal; direction?: string }) =>
    api.get(`/graph/entities/${id}/relations`, {
      params: opts?.direction ? { direction: opts.direction } : {},
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 获取关联实体(对应 GET /graph/entities/{id}/related) */
  getRelatedEntities: (id: string, opts?: { signal?: AbortSignal; top_k?: number }) =>
    api.get(`/graph/entities/${id}/related`, {
      params: { top_k: opts?.top_k ?? 10 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 从知识库构建图谱(POST /graph/build/from-knowledge-base) */
  buildFromKB: (items: KnowledgeItem[], opts?: { signal?: AbortSignal }) =>
    api.post('/graph/build/from-knowledge-base', { items }, opts?.signal ? { signal: opts.signal } : {}),

  /** 增量构建图谱(POST /graph/incremental-build) */
  incrementalBuild: (opts?: { signal?: AbortSignal; category?: string }) =>
    api.post<{
      processed: number
      total_documents: number
      entities_added: number
      relations_added: number
      errors: string[]
      stats: { entities: number; relations: number; types: number; orphan_entities: number }
    }>('/graph/incremental-build', {}, {
      params: opts?.category ? { category: opts.category } : {},
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 获取图谱统计(对应 GET /graph/stats) */
  getStats: (opts?: { signal?: AbortSignal }) =>
    api.get('/graph/stats', opts),

  /** 添加实体(POST /graph/entities) */
  addNode: (data: Partial<GraphNode> & { id: string; name: string; type: string }, opts?: { signal?: AbortSignal }) =>
    api.post('/graph/entities', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 添加关系(POST /graph/relations) */
  addEdge: (data: { src: string; dst: string; type: string; weight?: number }, opts?: { signal?: AbortSignal }) =>
    api.post('/graph/relations', data, opts?.signal ? { signal: opts.signal } : {}),

  /** 获取关系类型列表(GET /graph/relation-types) */
  getRelationTypes: (opts?: { signal?: AbortSignal }) =>
    api.get<{ items: Array<{ type: string; label: string; count: number; exists: boolean }>; active_count: number; total_defined: number }>('/graph/relation-types', opts),

  /** 搜索实体(GET /graph/search-entities) */
  searchEntities: (q: string, opts?: { signal?: AbortSignal; limit?: number }) =>
    api.get<{ items: GraphNode[]; total: number; query: string }>('/graph/search-entities', {
      params: { q, limit: opts?.limit ?? 20 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),

  /** 查询最短路径(GET /graph/path) */
  getPath: (src: string, dst: string, opts?: { signal?: AbortSignal; max_depth?: number }) =>
    api.get<{ src: string; dst: string; path: string[]; found: boolean; length: number }>('/graph/path', {
      params: { src, dst, max_depth: opts?.max_depth ?? 4 },
      ...(opts?.signal ? { signal: opts.signal } : {}),
    }),
}
