/**
 * 响应式 Hooks 测试 - Round 105
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import {
  useDeviceType,
  useOrientation,
  useSafeAreaInsets,
  useIsTouchDevice,
  useKeyboardMode,
  usePlatform,
  useAdaptiveColumns,
  useNetworkQuality,
} from './adaptive'

describe('adaptive hooks', () => {
  beforeEach(() => {
    // 重置 window.innerWidth
    Object.defineProperty(window, 'innerWidth', { value: 1280, writable: true, configurable: true })
    Object.defineProperty(window, 'innerHeight', { value: 720, writable: true, configurable: true })
  })

  it('useDeviceType returns desktop for 1280px', () => {
    Object.defineProperty(window, 'innerWidth', { value: 1920, configurable: true })
    Object.defineProperty(window, 'innerHeight', { value: 1080, configurable: true })
    const { result } = renderHook(() => useDeviceType())
    expect(result.current).toBe('desktop')
  })

  it('useDeviceType returns mobile for small width', () => {
    Object.defineProperty(window, 'innerWidth', { value: 400, configurable: true })
    Object.defineProperty(window, 'innerHeight', { value: 800, configurable: true })
    const { result } = renderHook(() => useDeviceType())
    expect(result.current).toBe('mobile')
  })

  it('useOrientation detects landscape', () => {
    Object.defineProperty(window, 'innerWidth', { value: 1920, configurable: true })
    Object.defineProperty(window, 'innerHeight', { value: 1080, configurable: true })
    const { result } = renderHook(() => useOrientation())
    expect(result.current).toBe('landscape')
  })

  it('useOrientation detects portrait', () => {
    Object.defineProperty(window, 'innerWidth', { value: 768, configurable: true })
    Object.defineProperty(window, 'innerHeight', { value: 1024, configurable: true })
    const { result } = renderHook(() => useOrientation())
    expect(result.current).toBe('portrait')
  })

  it('useSafeAreaInsets returns object', () => {
    const { result } = renderHook(() => useSafeAreaInsets())
    expect(result.current).toHaveProperty('top')
    expect(result.current).toHaveProperty('bottom')
    expect(result.current).toHaveProperty('left')
    expect(result.current).toHaveProperty('right')
  })

  it('useIsTouchDevice returns boolean', () => {
    const { result } = renderHook(() => useIsTouchDevice())
    expect(typeof result.current).toBe('boolean')
  })

  it('usePlatform returns valid value', () => {
    const { result } = renderHook(() => usePlatform())
    expect(['mac', 'windows', 'linux', 'ios', 'android', 'unknown']).toContain(result.current)
  })

  it('useKeyboardMode returns true on desktop', () => {
    const { result } = renderHook(() => useKeyboardMode())
    expect(result.current).toBe(true)
  })

  it('useAdaptiveColumns calculates columns', () => {
    const { result } = renderHook(() => useAdaptiveColumns(300, 16))
    // 1280 + 16 / (300 + 16) = 4
    expect(result.current).toBe(4)
  })

  it('useNetworkQuality returns valid value', () => {
    const { result } = renderHook(() => useNetworkQuality())
    expect(['fast', 'medium', 'slow', 'offline']).toContain(result.current)
  })
})
