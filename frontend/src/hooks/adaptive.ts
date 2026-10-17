/**
 * 多端适配 Hooks - Round 101
 */

import { useCallback, useEffect, useRef, useState } from 'react'

export type DeviceCategory = 'mobile' | 'tablet' | 'desktop'

interface NetworkInformation {
  effectiveType?: string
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

/** 设备类型 */
export function useDeviceType(): DeviceCategory {
  const [type, setType] = useState<DeviceCategory>('desktop')
  useEffect(() => {
    const update = () => {
      const w = window.innerWidth
      const h = window.innerHeight
      const min = Math.min(w, h)
      if (min < 600) setType('mobile')
      else if (min < 900) setType('tablet')
      else setType('desktop')
    }
    update()
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [])
  return type
}

export type Orientation = 'portrait' | 'landscape'

/** 横竖屏 */
export function useOrientation(): Orientation {
  const [orientation, setOrientation] = useState<Orientation>(() => {
    if (typeof window === 'undefined') return 'portrait'
    return window.innerWidth > window.innerHeight ? 'landscape' : 'portrait'
  })
  useEffect(() => {
    const update = () => {
      setOrientation(window.innerWidth > window.innerHeight ? 'landscape' : 'portrait')
    }
    window.addEventListener('resize', update)
    if (window.screen?.orientation) {
      window.screen.orientation.addEventListener('change', update)
    }
    return () => {
      window.removeEventListener('resize', update)
      if (window.screen?.orientation) {
        window.screen.orientation.removeEventListener('change', update)
      }
    }
  }, [])
  return orientation
}

export interface SafeAreaInsets {
  top: number
  right: number
  bottom: number
  left: number
}

/** 安全区(刘海/导航条) */
export function useSafeAreaInsets(): SafeAreaInsets {
  const [insets, setInsets] = useState<SafeAreaInsets>({ top: 0, right: 0, bottom: 0, left: 0 })
  useEffect(() => {
    const update = () => {
      const style = getComputedStyle(document.documentElement)
      const get = (name: string) => {
        const v = style.getPropertyValue(name).trim()
        if (!v) return 0
        const m = v.match(/^([\d.]+)/)
        return m && m[1] ? parseFloat(m[1]) : 0
      }
      setInsets({
        top: get('--sat') || get('env(safe-area-inset-top)'),
        right: get('--sar') || get('env(safe-area-inset-right)'),
        bottom: get('--sab') || get('env(safe-area-inset-bottom)'),
        left: get('--sal') || get('env(safe-area-inset-left)'),
      })
    }
    update()
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [])
  return insets
}

export interface SwipeHandlers {
  onSwipeLeft?: () => void
  onSwipeRight?: () => void
  onSwipeUp?: () => void
  onSwipeDown?: () => void
}

interface SwipeOptions extends SwipeHandlers {
  threshold?: number
  preventDefaultTouchmoveEvent?: boolean
}

/** 滑动手势 */
export function useSwipeGesture(options: SwipeOptions) {
  const { threshold = 50, preventDefaultTouchmoveEvent = false } = options
  const ref = useRef<HTMLElement | null>(null)
  const start = useRef<{ x: number; y: number } | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return

    const onStart = (e: TouchEvent) => {
      const t = e.touches[0]
      if (!t) return
      start.current = { x: t.clientX, y: t.clientY }
    }
    const onMove = (e: TouchEvent) => {
      if (preventDefaultTouchmoveEvent) e.preventDefault()
    }
    const onEnd = (e: TouchEvent) => {
      if (!start.current) return
      const t = e.changedTouches[0]
      if (!t) return
      const dx = t.clientX - start.current.x
      const dy = t.clientY - start.current.y
      const absX = Math.abs(dx)
      const absY = Math.abs(dy)
      if (Math.max(absX, absY) < threshold) {
        start.current = null
        return
      }
      if (absX > absY) {
        if (dx > 0) options.onSwipeRight?.()
        else options.onSwipeLeft?.()
      } else {
        if (dy > 0) options.onSwipeDown?.()
        else options.onSwipeUp?.()
      }
      start.current = null
    }
    el.addEventListener('touchstart', onStart, { passive: true })
    el.addEventListener('touchmove', onMove, { passive: !preventDefaultTouchmoveEvent })
    el.addEventListener('touchend', onEnd, { passive: true })
    return () => {
      el.removeEventListener('touchstart', onStart)
      el.removeEventListener('touchmove', onMove)
      el.removeEventListener('touchend', onEnd)
    }
  }, [options, threshold, preventDefaultTouchmoveEvent])

  return ref
}

interface LongPressOptions {
  delay?: number
  onLongPress: () => void
  onCancel?: () => void
}

/** 长按手势 */
export function useLongPress({ delay = 500, onLongPress, onCancel }: LongPressOptions) {
  const ref = useRef<HTMLElement | null>(null)
  const timerRef = useRef<number | null>(null)
  const triggered = useRef(false)

  const start = useCallback(
    (_e: TouchEvent | MouseEvent) => {
      triggered.current = false
      timerRef.current = window.setTimeout(() => {
        triggered.current = true
        onLongPress()
      }, delay)
    },
    [delay, onLongPress]
  )

  const cancel = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
    if (!triggered.current) onCancel?.()
    triggered.current = false
  }, [onCancel])

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.addEventListener('mousedown', start as EventListener)
    el.addEventListener('touchstart', start as EventListener)
    el.addEventListener('mouseup', cancel)
    el.addEventListener('mouseleave', cancel)
    el.addEventListener('touchend', cancel)
    el.addEventListener('touchcancel', cancel)
    return () => {
      el.removeEventListener('mousedown', start as EventListener)
      el.removeEventListener('touchstart', start as EventListener)
      el.removeEventListener('mouseup', cancel)
      el.removeEventListener('mouseleave', cancel)
      el.removeEventListener('touchend', cancel)
      el.removeEventListener('touchcancel', cancel)
      if (timerRef.current !== null) clearTimeout(timerRef.current)
    }
  }, [start, cancel])

  return ref
}

/** 触摸目标最小尺寸(44pt 适老/适小屏) */
export function useTouchTarget(): { minWidth: number; minHeight: number } {
  const min = 44
  return { minWidth: min, minHeight: min }
}

/** 网络质量(简化版) */
export type NetworkQuality = 'fast' | 'medium' | 'slow' | 'offline'

export function useNetworkQuality(): NetworkQuality {
  const [quality, setQuality] = useState<NetworkQuality>('fast')
  useEffect(() => {
    const update = () => {
      const nav = navigator as NavigatorWithConnection
      const conn = nav.connection
      if (!navigator.onLine) {
        setQuality('offline')
        return
      }
      if (!conn) {
        setQuality('fast')
        return
      }
      const et = conn.effectiveType
      if (et === '4g') setQuality('fast')
      else if (et === '3g') setQuality('medium')
      else setQuality('slow')
    }
    update()
    window.addEventListener('online', update)
    window.addEventListener('offline', update)
    const nav = navigator as NavigatorWithConnection
    const conn = nav.connection
    if (conn) conn.addEventListener?.('change', update)
    return () => {
      window.removeEventListener('online', update)
      window.removeEventListener('offline', update)
      if (conn) conn.removeEventListener?.('change', update)
    }
  }, [])
  return quality
}

/** 触觉反馈(若设备支持) */
export function useHapticFeedback() {
  return useCallback((pattern: number | number[] = 10) => {
    if (typeof navigator === 'undefined') return
    if ('vibrate' in navigator) {
      try {
        navigator.vibrate(pattern)
      } catch {
        // 某些设备 vibrate 会抛错
      }
    }
  }, [])
}

/** 全屏切换 */
export function useFullscreen() {
  const [isFullscreen, setIsFullscreen] = useState(false)
  useEffect(() => {
    const update = () => setIsFullscreen(!!document.fullscreenElement)
    document.addEventListener('fullscreenchange', update)
    return () => document.removeEventListener('fullscreenchange', update)
  }, [])
  const enter = useCallback(async () => {
    try {
      await document.documentElement.requestFullscreen()
    } catch {
      // ignore
    }
  }, [])
  const exit = useCallback(async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
    } catch {
      // ignore
    }
  }, [])
  const toggle = useCallback(() => {
    if (isFullscreen) exit()
    else enter()
  }, [isFullscreen, enter, exit])
  return { isFullscreen, enter, exit, toggle }
}

/** 自适应列数:根据容器宽度和最小列宽 */
export function useAdaptiveColumns(minColWidth: number, gap: number = 16): number {
  const [columns, setColumns] = useState(1)
  useEffect(() => {
    const update = () => {
      const w = window.innerWidth
      const cols = Math.max(1, Math.floor((w + gap) / (minColWidth + gap)))
      setColumns(cols)
    }
    update()
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [minColWidth, gap])
  return columns
}

/** 平台判断(快捷 hook) */
export function usePlatform(): 'mac' | 'windows' | 'linux' | 'ios' | 'android' | 'unknown' {
  const [platform, setPlatform] = useState<'mac' | 'windows' | 'linux' | 'ios' | 'android' | 'unknown'>('unknown')
  useEffect(() => {
    const ua = navigator.userAgent.toLowerCase()
    if (/mac/.test(ua)) setPlatform('mac')
    else if (/win/.test(ua)) setPlatform('windows')
    else if (/linux/.test(ua)) setPlatform('linux')
    else if (/iphone|ipad|ipod/.test(ua)) setPlatform('ios')
    else if (/android/.test(ua)) setPlatform('android')
    else setPlatform('unknown')
  }, [])
  return platform
}

/** 是否为触摸设备 */
export function useIsTouchDevice(): boolean {
  const [touch, setTouch] = useState(false)
  useEffect(() => {
    const nav = navigator as NavigatorWithConnection
    setTouch(
      'ontouchstart' in window ||
        nav.maxTouchPoints > 0 ||
        (nav.msMaxTouchPoints ?? 0) > 0
    )
  }, [])
  return touch
}

/** 是否为键盘焦点模式(非触摸) */
export function useKeyboardMode(): boolean {
  const [keyboard, setKeyboard] = useState(true)
  const isTouch = useIsTouchDevice()
  useEffect(() => {
    if (isTouch) {
      setKeyboard(false)
      return
    }
    const onMouseDown = () => setKeyboard(false)
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Tab') setKeyboard(true)
    }
    window.addEventListener('mousedown', onMouseDown)
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('mousedown', onMouseDown)
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [isTouch])
  return keyboard
}
