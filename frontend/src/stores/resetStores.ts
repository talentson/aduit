import { useAuthStore } from './auth'
import { useAuditStore } from './audit'
import { useKnowledgeStore } from './knowledge'
import { useDocumentStore } from './documents'
import { useReportStore, useSyncStore } from './sync'

export async function resetAllStores() {
  const authState = useAuthStore.getState()
  if (authState.logout) {
    await authState.logout()
  } else {
    useAuthStore.persist.clearStorage()
  }

  useAuditStore.getState().reset()
  useKnowledgeStore.getState().reset()
  useDocumentStore.getState().reset()
  useReportStore.getState().reset()
  useSyncStore.getState().reset()
}
