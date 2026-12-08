import { useEffect, useRef } from 'react'

export function useUnsavedChanges(dirty: boolean) {
  const dirtyRef = useRef(dirty)
  dirtyRef.current = dirty

  useEffect(() => {
    if (!dirty) return
    const onUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', onUnload)
    return () => window.removeEventListener('beforeunload', onUnload)
  }, [dirty])

  return {
    confirmLeave: () => (dirtyRef.current ? window.confirm('当前步骤有未保存的内容，确定要离开吗？') : true),
    syncDirty: (value: boolean) => {
      dirtyRef.current = value
    },
  }
}
