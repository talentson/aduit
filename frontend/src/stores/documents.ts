import { create } from 'zustand'
import type { Document, AuditProject } from '../types'
import { documentAPI } from '../api/document'
import { auditAPI } from '../api/audit'
import { parseError } from '../utils/errorHandler'
import { createAbortScopeFactory, isAbortError } from '../utils/storeHelpers'

const _scopeFactory = createAbortScopeFactory()

interface DocumentState {
  projectId: string | null
  projects: AuditProject[]
  documents: Document[]
  loading: boolean
  uploading: boolean
  error: string | null
  setProjectId: (projectId: string | null) => void
  setDocuments: (docs: Document[]) => void
  addDocument: (doc: Document) => void
  removeDocument: (id: string) => void
  setLoading: (loading: boolean) => void
  setUploading: (uploading: boolean) => void
  setError: (error: string | null) => void
  fetchProjects: () => Promise<void>
  fetchDocuments: (projectId?: string) => Promise<void>
  uploadDocument: (file: File, projectId?: string) => Promise<void>
  reset: () => void
}

const docInitialState = {
  projectId: null as string | null,
  projects: [] as AuditProject[],
  documents: [] as Document[],
  loading: false,
  uploading: false,
  error: null as string | null,
}

export const useDocumentStore = create<DocumentState>((set, get) => ({
  ...docInitialState,
  setProjectId: (projectId) => set({ projectId }),
  setDocuments: (docs) => set({ documents: docs }),
  addDocument: (doc) => set((s) => ({ documents: [...s.documents, doc] })),
  removeDocument: (id) => set((s) => ({ documents: s.documents.filter((d) => d.id !== id) })),
  setLoading: (loading) => set({ loading }),
  setUploading: (uploading) => set({ uploading }),
  setError: (error) => set({ error }),

  fetchProjects: async () => {
    const scope = _scopeFactory.create()
    try {
      const resp = await auditAPI.list({ signal: scope.controller.signal }) as any
      if (scope.id !== _scopeFactory.nextId()) return
      const projects = Array.isArray(resp) ? resp : (resp?.items || resp?.data?.items || [])
      set({ projects: projects || [] })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message })
    }
  },

  fetchDocuments: async (projectId?: string) => {
    const pid = projectId ?? get().projectId

    const scope = _scopeFactory.create()

    set({ loading: true, error: null })
    try {
      const response = await documentAPI.list({ signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      const responseWithItems = response as { items?: Document[] } | Document[]
      const allDocs = (Array.isArray(responseWithItems) ? responseWithItems : responseWithItems.items) || []
      const docs = pid
        ? allDocs.filter((d) => d.project_id === pid)
        : allDocs
      set({ documents: docs, loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  uploadDocument: async (file: File, projectId?: string) => {
    const pid = projectId ?? get().projectId
    if (!pid) return

    const scope = _scopeFactory.create()

    set({ uploading: true, error: null })
    try {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('project_id', pid)
      const doc = await documentAPI.upload(formData, { signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      set((s) => ({ documents: [...s.documents, doc as Document], uploading: false }))
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, uploading: false })
    }
  },

  reset: () => set(docInitialState),
}))