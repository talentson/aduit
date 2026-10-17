import { create } from 'zustand'
import type { AuditProject, CreateProjectRequest } from '../types'
import { auditAPI } from '../api/audit'
import { parseError } from '../utils/errorHandler'
import { isAbortError } from '../utils/storeHelpers'

interface AuditState {
  projects: AuditProject[]
  currentProject: AuditProject | null
  loading: boolean
  error: string | null
  fetchProjectsAbortController: AbortController | null
  createProjectAbortController: AbortController | null
  deleteProjectAbortController: AbortController | null
  setProjects: (projects: AuditProject[]) => void
  setCurrentProject: (project: AuditProject | null) => void
  addProject: (project: AuditProject) => void
  removeProject: (id: string) => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void
  fetchProjects: () => Promise<void>
  createProject: (data: CreateProjectRequest) => Promise<void>
  deleteProject: (id: string) => Promise<void>
  reset: () => void
}

const initialState = {
  projects: [] as AuditProject[],
  currentProject: null as AuditProject | null,
  loading: false,
  error: null as string | null,
  fetchProjectsAbortController: null as AbortController | null,
  createProjectAbortController: null as AbortController | null,
  deleteProjectAbortController: null as AbortController | null,
}

export const useAuditStore = create<AuditState>((set, get) => ({
  ...initialState,
  setProjects: (projects) => set({ projects }),
  setCurrentProject: (project) => set({ currentProject: project }),
  addProject: (project) => set((s) => ({ projects: [...s.projects, project] })),
  removeProject: (id) => set((s) => ({ projects: s.projects.filter((p) => p.id !== id) })),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),

  fetchProjects: async () => {
    const controller = get().fetchProjectsAbortController
    if (controller) controller.abort()

    const newController = new AbortController()
    set({ fetchProjectsAbortController: newController, loading: true, error: null })
    try {
      const resp = await auditAPI.list({ signal: newController.signal }) as any
      if (newController.signal.aborted) return
      const projects = Array.isArray(resp) ? resp : (resp?.items || resp?.data?.items || [])
      set({ projects: projects as AuditProject[], loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  createProject: async (data: CreateProjectRequest) => {
    const controller = get().createProjectAbortController
    if (controller) controller.abort()

    const newController = new AbortController()
    set({ createProjectAbortController: newController, loading: true, error: null })
    try {
      const project = await auditAPI.create(data, { signal: newController.signal })
      if (newController.signal.aborted) return
      set((s) => ({ projects: [...s.projects, project as AuditProject], loading: false }))
    } catch (error: unknown) {
      if (isAbortError(error)) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  deleteProject: async (id: string) => {
    const controller = get().deleteProjectAbortController
    if (controller) controller.abort()

    const newController = new AbortController()
    set({ deleteProjectAbortController: newController, loading: true, error: null })
    try {
      await auditAPI.delete(id, { signal: newController.signal })
      if (newController.signal.aborted) return
      set((s) => ({ projects: s.projects.filter((p) => p.id !== id), loading: false }))
    } catch (error: unknown) {
      if (isAbortError(error)) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  reset: () => set((state) => {
    Object.values([state.fetchProjectsAbortController, state.createProjectAbortController, state.deleteProjectAbortController])
      .filter(Boolean)
      .forEach((c) => c!.abort())
    return initialState
  }),
}))