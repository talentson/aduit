import { create } from 'zustand'
import type { SyncTask, SyncStats } from '../types'

interface SyncState {
  importTasks: SyncTask[]
  exportTasks: SyncTask[]
  stats: SyncStats | null
  setImportTasks: (tasks: SyncTask[]) => void
  setExportTasks: (tasks: SyncTask[]) => void
  setStats: (stats: SyncStats) => void
}

export const useSyncStore = create<SyncState>((set) => ({
  importTasks: [],
  exportTasks: [],
  stats: null,
  setImportTasks: (tasks) => set({ importTasks: tasks }),
  setExportTasks: (tasks) => set({ exportTasks: tasks }),
  setStats: (stats) => set({ stats }),
}))
