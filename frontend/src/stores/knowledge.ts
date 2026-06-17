import { create } from 'zustand'
import type { KnowledgeItem, KnowledgeSearchResult, ImportRequest } from '../types'
import { knowledgeAPI } from '../api/knowledge'
import { analysisAPI } from '../api/ai'
import { parseError } from '../utils/errorHandler'
import { createAbortScopeFactory, isAbortError } from '../utils/storeHelpers'

const _scopeFactory = createAbortScopeFactory()

interface KnowledgeState {
  items: KnowledgeItem[]
  searchResults: KnowledgeSearchResult[]
  ragAnswer: string | null
  stats: { total_items: number } | null
  loading: boolean
  itemsLoading: boolean
  error: string | null
  setItems: (items: KnowledgeItem[]) => void
  setSearchResults: (results: KnowledgeSearchResult[]) => void
  setRagAnswer: (answer: string | null) => void
  addItem: (item: KnowledgeItem) => void
  setLoading: (loading: boolean) => void
  setItemsLoading: (loading: boolean) => void
  setError: (error: string | null) => void
  searchKnowledge: (keyword: string, limit?: number, category?: string | null) => Promise<void>
  addKnowledgeItem: (data: ImportRequest) => Promise<void>
  /** RAG 问答 — 使用 /analysis/chat 端点实现 */
  ragQuery: (question: string, contextLimit?: number) => Promise<void>
  fetchItems: () => Promise<void>
  fetchStats: () => Promise<void>
  updateItem: (id: string, data: ImportRequest) => Promise<void>
  deleteItem: (id: string) => Promise<void>
  reset: () => void
}

const knowledgeInitialState = {
  items: [] as KnowledgeItem[],
  searchResults: [] as KnowledgeSearchResult[],
  ragAnswer: null as string | null,
  stats: null as { total_items: number } | null,
  loading: false,
  itemsLoading: false,
  error: null as string | null,
}

export const useKnowledgeStore = create<KnowledgeState>((set) => ({
  ...knowledgeInitialState,
  setItems: (items) => set({ items }),
  setSearchResults: (results) => set({ searchResults: results }),
  setRagAnswer: (answer) => set({ ragAnswer: answer }),
  addItem: (item) => set((s) => ({ items: [...s.items, item] })),
  setLoading: (loading) => set({ loading }),
  setItemsLoading: (itemsLoading) => set({ itemsLoading }),
  setError: (error) => set({ error }),

  searchKnowledge: async (keyword: string, limit = 10, category: string | null = null) => {
    const scope = _scopeFactory.create()
    set({ loading: true, error: null })
    try {
      const result = await knowledgeAPI.search({ keyword, limit, category }, { signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      // 搜索返回 { total, results: [...] }，兼容处理
      const results = (result as any)?.results || (result as any)?.items || []
      set({ searchResults: results as KnowledgeSearchResult[], loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  addKnowledgeItem: async (data: ImportRequest) => {
    const scope = _scopeFactory.create()
    set({ loading: true, error: null })
    try {
      const item = await knowledgeAPI.import(data, { signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      set((s) => ({ items: [...s.items, item as KnowledgeItem], loading: false }))
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  /** RAG 问答 — 使用 /analysis/chat 端点替代原 /knowledge/rag/ask */
  ragQuery: async (question: string, _contextLimit = 5) => {
    const scope = _scopeFactory.create()
    set({ loading: true, error: null })
    try {
      // 后端无独立 RAG 端点，使用 AI 对话实现
      const result = await analysisAPI.chat(
        { message: question, system_prompt: '你是一个审计知识库助手，请根据审计专业知识回答问题。' },
        { signal: scope.controller.signal },
      )
      if (scope.id !== _scopeFactory.nextId()) return
      const answer = (result as any)?.content || ''
      set({ ragAnswer: answer, loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  fetchItems: async () => {
    const scope = _scopeFactory.create()
    set({ itemsLoading: true })
    try {
      const data = await knowledgeAPI.listItems({ signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      // 兼容分页结构 { items: [...] }
      const items = (data as any)?.items || (Array.isArray(data) ? data : [])
      set({ items: items as KnowledgeItem[], itemsLoading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, itemsLoading: false })
    }
  },

  fetchStats: async () => {
    const scope = _scopeFactory.create()
    try {
      const data = await knowledgeAPI.getStats({ signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      set({ stats: data as { total_items: number } })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message })
    }
  },

  updateItem: async (id: string, data: ImportRequest) => {
    const scope = _scopeFactory.create()
    set({ loading: true, error: null })
    try {
      await knowledgeAPI.updateItem(id, data, { signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      set({ loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  deleteItem: async (id: string) => {
    const scope = _scopeFactory.create()
    set({ loading: true, error: null })
    try {
      await knowledgeAPI.deleteItem(id, { signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      set((s) => ({ items: s.items.filter((item) => item.id !== id), loading: false }))
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  reset: () => set(knowledgeInitialState),
}))