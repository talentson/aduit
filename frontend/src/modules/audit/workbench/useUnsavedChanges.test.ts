import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook } from '@testing-library/react'
import { useUnsavedChanges } from './useUnsavedChanges'

describe('useUnsavedChanges', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('无未保存内容时可以直接离开', () => {
    const { result } = renderHook(() => useUnsavedChanges(false))
    expect(result.current.confirmLeave()).toBe(true)
  })

  it('有未保存内容且用户取消则留下', () => {
    vi.stubGlobal('confirm', vi.fn(() => false))
    const { result } = renderHook(() => useUnsavedChanges(true))
    expect(result.current.confirmLeave()).toBe(false)
    expect(window.confirm).toHaveBeenCalledWith('当前步骤有未保存的内容，确定要离开吗？')
  })

  it('有未保存内容且用户确认则允许离开', () => {
    vi.stubGlobal('confirm', vi.fn(() => true))
    const { result } = renderHook(() => useUnsavedChanges(true))
    expect(result.current.confirmLeave()).toBe(true)
  })

  it('syncDirty(false) 后立刻可离开，不必等下一次渲染', () => {
    vi.stubGlobal('confirm', vi.fn(() => false))
    const { result } = renderHook(() => useUnsavedChanges(true))
    result.current.syncDirty(false)
    expect(result.current.confirmLeave()).toBe(true)
    expect(window.confirm).not.toHaveBeenCalled()
  })
})
