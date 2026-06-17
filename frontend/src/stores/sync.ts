import { create } from 'zustand'
import type { AuditReport, SyncTask, SyncStats } from '../types'
import { syncAPI, projectSyncAPI } from '../api/sync'
import { parseError } from '../utils/errorHandler'
import { createAbortScopeFactory, isAbortError } from '../utils/storeHelpers'

const _scopeFactory = createAbortScopeFactory()

interface ReportState {
  reports: AuditReport[]
  currentReport: AuditReport | null
  loading: boolean
  error: string | null
  setReports: (reports: AuditReport[]) => void
  setCurrentReport: (report: AuditReport | null) => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void
  reset: () => void
}

const reportInitialState = {
  reports: [] as AuditReport[],
  currentReport: null as AuditReport | null,
  loading: false,
  error: null as string | null,
}

export const useReportStore = create<ReportState>((set) => ({
  ...reportInitialState,
  setReports: (reports) => set({ reports }),
  setCurrentReport: (report) => set({ currentReport: report }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),
  reset: () => set(reportInitialState),
}))

interface SyncState {
  importTasks: SyncTask[]
  exportTasks: SyncTask[]
  tasks: SyncTask[]
  stats: SyncStats
  loading: boolean
  error: string | null
  setImportTasks: (tasks: SyncTask[]) => void
  setExportTasks: (tasks: SyncTask[]) => void
  setTasks: (tasks: SyncTask[]) => void
  setStats: (stats: SyncStats) => void
  setLoading: (loading: boolean) => void
  setError: (error: string | null) => void
  fetchSyncStatus: () => Promise<void>
  triggerSync: (projectId: string) => Promise<void>
  reset: () => void
}

const syncInitialState = {
  importTasks: [] as SyncTask[],
  exportTasks: [] as SyncTask[],
  tasks: [] as SyncTask[],
  stats: { total: 0, completed: 0, failed: 0, pending: 0, success_rate: 0, today_imports: 0, today_exports: 0 } as SyncStats,
  loading: false,
  error: null as string | null,
}

export const useSyncStore = create<SyncState>((set) => ({
  ...syncInitialState,
  setImportTasks: (importTasks) => set({ importTasks }),
  setExportTasks: (exportTasks) => set({ exportTasks }),
  setTasks: (tasks) => set({ tasks }),
  setStats: (stats) => set({ stats }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),

  fetchSyncStatus: async () => {
    const scope = _scopeFactory.create()

    set({ loading: true, error: null })
    try {
      const [tasks, importTasks, exportTasks, stats] = await Promise.all([
        syncAPI.list({ signal: scope.controller.signal }) as Promise<SyncTask[]>,
        syncAPI.getImportTasks({ signal: scope.controller.signal }).then((r) => (r as { data: unknown }).data as SyncTask[]),
        syncAPI.getExportTasks({ signal: scope.controller.signal }).then((r) => (r as { data: unknown }).data as SyncTask[]),
        syncAPI.getStats({ signal: scope.controller.signal }).then((r) => (r as { data: unknown }).data as SyncStats),
      ])
      if (scope.id !== _scopeFactory.nextId()) return
      set({ tasks, importTasks, exportTasks, stats, loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  triggerSync: async (projectId: string) => {
    const scope = _scopeFactory.create()

    set({ loading: true, error: null })
    try {
      await projectSyncAPI.syncProject(projectId, { signal: scope.controller.signal })
      if (scope.id !== _scopeFactory.nextId()) return
      set({ loading: false })
    } catch (error: unknown) {
      if (isAbortError(error)) return
      if (scope.id !== _scopeFactory.nextId()) return
      set({ error: parseError(error).message, loading: false })
    }
  },

  reset: () => set(syncInitialState),
}))