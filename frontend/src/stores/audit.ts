import { create } from 'zustand'
import type { AuditProject } from '../types'

interface AuditState {
  projects: AuditProject[]
  currentProject: AuditProject | null
  setProjects: (projects: AuditProject[]) => void
  setCurrentProject: (project: AuditProject | null) => void
}

export const useAuditStore = create<AuditState>((set) => ({
  projects: [],
  currentProject: null,
  setProjects: (projects) => set({ projects }),
  setCurrentProject: (project) => set({ currentProject: project }),
}))
