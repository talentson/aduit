/**
 * 设备检测工具测试 - Round 104
 */
import { describe, it, expect } from 'vitest'
import {
  detectDevice,
  isTouchDevice,
  isIOS,
  isAndroid,
  isSlowNetwork,
  getNetworkInfo,
  getPlatform,
  getDevicePixelRatio,
  getViewportSize,
  isLandscape,
  browserSupport,
} from '../utils/device'

describe('device utils', () => {
  it('detectDevice returns a valid type', () => {
    const t = detectDevice()
    expect(['mobile', 'tablet', 'desktop']).toContain(t)
  })

  it('isTouchDevice is boolean', () => {
    expect(typeof isTouchDevice()).toBe('boolean')
  })

  it('isIOS is boolean', () => {
    expect(typeof isIOS()).toBe('boolean')
  })

  it('isAndroid is boolean', () => {
    expect(typeof isAndroid()).toBe('boolean')
  })

  it('getNetworkInfo returns object', () => {
    const info = getNetworkInfo()
    expect(typeof info).toBe('object')
  })

  it('isSlowNetwork is boolean', () => {
    expect(typeof isSlowNetwork()).toBe('boolean')
  })

  it('getPlatform returns valid value', () => {
    const p = getPlatform()
    expect(['mac', 'windows', 'linux', 'ios', 'android', 'unknown']).toContain(p)
  })

  it('getDevicePixelRatio is number', () => {
    expect(typeof getDevicePixelRatio()).toBe('number')
  })

  it('getViewportSize has width/height', () => {
    const v = getViewportSize()
    expect(v).toHaveProperty('width')
    expect(v).toHaveProperty('height')
  })

  it('isLandscape is boolean', () => {
    expect(typeof isLandscape()).toBe('boolean')
  })

  it('browserSupport has known keys', () => {
    expect(browserSupport).toHaveProperty('localStorage')
    expect(browserSupport).toHaveProperty('webgl')
    expect(browserSupport).toHaveProperty('indexedDB')
  })
})
