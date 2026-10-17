/**
 * 设备检测与响应式辅助 - Round 67
 */

export type DeviceType = 'mobile' | 'tablet' | 'desktop'

interface NetworkInformation {
  effectiveType?: EffectiveConnectionType
  downlink?: number
  rtt?: number
  saveData?: boolean
  addEventListener?: (type: string, listener: EventListener) => void
  removeEventListener?: (type: string, listener: EventListener) => void
}

interface NavigatorWithConnection extends Navigator {
  connection?: NetworkInformation
  mozConnection?: NetworkInformation
  webkitConnection?: NetworkInformation
  msMaxTouchPoints?: number
}

export function detectDevice(): DeviceType {
  if (typeof window === 'undefined') return 'desktop'
  const w = window.innerWidth
  if (w < 768) return 'mobile'
  if (w < 1200) return 'tablet'
  return 'desktop'
}

export function isTouchDevice(): boolean {
  if (typeof window === 'undefined') return false
  const nav = navigator as NavigatorWithConnection
  return (
    'ontouchstart' in window ||
    nav.maxTouchPoints > 0 ||
    (nav.msMaxTouchPoints ?? 0) > 0
  )
}

export function isIOS(): boolean {
  if (typeof navigator === 'undefined') return false
  return /iPad|iPhone|iPod/.test(navigator.userAgent)
}

export function isAndroid(): boolean {
  if (typeof navigator === 'undefined') return false
  return /Android/.test(navigator.userAgent)
}

export type EffectiveConnectionType = '4g' | '3g' | '2g' | 'slow-2g' | 'unknown'

interface NetworkInformation {
  effectiveType?: EffectiveConnectionType
  downlink?: number
  rtt?: number
  saveData?: boolean
}

export function getNetworkInfo(): NetworkInformation {
  if (typeof navigator === 'undefined') return {}
  const nav = navigator as NavigatorWithConnection
  const conn = nav.connection || nav.mozConnection || nav.webkitConnection
  if (!conn) return {}
  return {
    effectiveType: conn.effectiveType,
    downlink: conn.downlink,
    rtt: conn.rtt,
    saveData: conn.saveData,
  }
}

export function isSlowNetwork(): boolean {
  const info = getNetworkInfo()
  if (info.saveData) return true
  if (info.effectiveType && ['2g', 'slow-2g'].includes(info.effectiveType)) return true
  if (info.downlink !== undefined && info.downlink < 1) return true
  return false
}

/**
 * 浏览器能力检测
 */
export const browserSupport = {
  serviceWorker: typeof navigator !== 'undefined' && 'serviceWorker' in navigator,
  webp: typeof document !== 'undefined' && document.createElement('canvas').toDataURL('image/webp').startsWith('data:image/webp'),
  webgl: (() => {
    if (typeof document === 'undefined') return false
    try {
      const canvas = document.createElement('canvas')
      return !!(canvas.getContext('webgl') || canvas.getContext('experimental-webgl'))
    } catch {
      return false
    }
  })(),
  intersectionObserver: typeof window !== 'undefined' && 'IntersectionObserver' in window,
  indexedDB: typeof window !== 'undefined' && 'indexedDB' in window,
  localStorage: (() => {
    if (typeof window === 'undefined') return false
    try {
      window.localStorage.setItem('__test__', '1')
      window.localStorage.removeItem('__test__')
      return true
    } catch {
      return false
    }
  })(),
  geolocation: typeof navigator !== 'undefined' && 'geolocation' in navigator,
  notification: typeof window !== 'undefined' && 'Notification' in window,
  share: typeof navigator !== 'undefined' && 'share' in navigator,
  clipboard: typeof navigator !== 'undefined' && 'clipboard' in navigator,
}

/**
 * 平台判断
 */
export function getPlatform(): 'mac' | 'windows' | 'linux' | 'ios' | 'android' | 'unknown' {
  if (typeof navigator === 'undefined') return 'unknown'
  const ua = navigator.userAgent.toLowerCase()
  if (/mac/.test(ua)) return 'mac'
  if (/win/.test(ua)) return 'windows'
  if (/linux/.test(ua)) return 'linux'
  if (/iphone|ipad|ipod/.test(ua)) return 'ios'
  if (/android/.test(ua)) return 'android'
  return 'unknown'
}

/**
 * 设备像素比
 */
export function getDevicePixelRatio(): number {
  if (typeof window === 'undefined') return 1
  return window.devicePixelRatio || 1
}

/**
 * 视口尺寸
 */
export function getViewportSize(): { width: number; height: number } {
  if (typeof window === 'undefined') return { width: 0, height: 0 }
  return { width: window.innerWidth, height: window.innerHeight }
}

/**
 * 是否横屏
 */
export function isLandscape(): boolean {
  const v = getViewportSize()
  return v.width > v.height
}
