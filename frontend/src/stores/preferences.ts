import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface PreferencesState {
  sidebarState: 'expanded' | 'collapsed'
  setSidebarState: (state: 'expanded' | 'collapsed') => void
}

export const usePreferencesStore = create<PreferencesState>()(
  persist(
    (set) => ({
      sidebarState: 'expanded',
      setSidebarState: (state) => set({ sidebarState: state }),
    }),
    { name: 'audit-preferences' }
  )
)