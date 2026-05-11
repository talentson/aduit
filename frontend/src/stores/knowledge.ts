import { create } from 'zustand'

interface Knowledge {
  knowledge_id: string
  title: string
  content: string
  category: string
  tags: string[]
  created_at: string
}

interface LoadingState {
  isLoading: boolean
  loadingMessage: string
  progress: number
}

interface ErrorState {
  hasError: boolean
  errorMessage: string
  errorCode: string | null
}

interface KnowledgeState {
  knowledgeList: Knowledge[]
  selectedKnowledge: Knowledge | null
  loading: LoadingState
  error: ErrorState
  searchQuery: string
  category: string | null
  
  setKnowledgeList: (list: Knowledge[]) => void
  setSelectedKnowledge: (knowledge: Knowledge | null) => void
  setSearchQuery: (query: string) => void
  setCategory: (category: string | null) => void
  setLoading: (isLoading: boolean, message?: string, progress?: number) => void
  setError: (hasError: boolean, message?: string, code?: string | null) => void
  clearError: () => void
}

export const useKnowledgeStore = create<KnowledgeState>((set) => ({
  knowledgeList: [],
  selectedKnowledge: null,
  loading: { isLoading: false, loadingMessage: '', progress: 0 },
  error: { hasError: false, errorMessage: '', errorCode: null },
  searchQuery: '',
  category: null,

  setKnowledgeList: (list) => set({ knowledgeList: list }),
  setSelectedKnowledge: (knowledge) => set({ selectedKnowledge: knowledge }),
  setSearchQuery: (query) => set({ searchQuery: query }),
  setCategory: (category) => set({ category }),
  setLoading: (isLoading, message = '', progress = 0) =>
    set({ loading: { isLoading, loadingMessage: message, progress } }),
  setError: (hasError, message = '', code = null) =>
    set({ error: { hasError, errorMessage: message, errorCode: code } }),
  clearError: () =>
    set({ error: { hasError: false, errorMessage: '', errorCode: null } }),
}))
