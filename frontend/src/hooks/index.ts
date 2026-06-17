// R73-R74: 通用 Hook 集合
import { useCallback, useEffect, useRef, useState } from 'react'

// ────────────────────────────────────────────────────────
// useOnClickOutside: 点击外部关闭
// ────────────────────────────────────────────────────────
export function useOnClickOutside(
  ref: React.RefObject<HTMLElement | null>,
  handler: (event: MouseEvent | TouchEvent) => void,
  enabled: boolean = true,
) {
  useEffect(() => {
    if (!enabled) return
    const listener = (event: MouseEvent | TouchEvent) => {
      if (!ref.current || ref.current.contains(event.target as Node)) return
      handler(event)
    }
    document.addEventListener('mousedown', listener)
    document.addEventListener('touchstart', listener)
    return () => {
      document.removeEventListener('mousedown', listener)
      document.removeEventListener('touchstart', listener)
    }
  }, [ref, handler, enabled])
}

// ────────────────────────────────────────────────────────
// useHotkey: 键盘快捷键
// ────────────────────────────────────────────────────────
export function useHotkey(
  key: string,
  callback: (e: KeyboardEvent) => void,
  options: {
    ctrl?: boolean
    shift?: boolean
    alt?: boolean
    meta?: boolean
    preventDefault?: boolean
  } = {},
) {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (options.ctrl && !(e.ctrlKey || e.metaKey)) return
      if (options.shift && !e.shiftKey) return
      if (options.alt && !e.altKey) return
      if (e.key.toLowerCase() !== key.toLowerCase()) return
      if (options.preventDefault !== false) e.preventDefault()
      callback(e)
    }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [key, callback, options.ctrl, options.shift, options.alt])
}

// ────────────────────────────────────────────────────────
// useRetry: 网络/异步操作自动重试 + 退避
// ────────────────────────────────────────────────────────
export interface UseRetryOptions {
  maxAttempts?: number
  baseDelayMs?: number
  maxDelayMs?: number
  shouldRetry?: (err: unknown) => boolean
}

export function useRetry<T>(fn: () => Promise<T>, opts: UseRetryOptions = {}) {
  const {
    maxAttempts = 3,
    baseDelayMs = 400,
    maxDelayMs = 5000,
    shouldRetry = () => true,
  } = opts
  const [state, setState] = useState<{
    loading: boolean
    data: T | null
    error: Error | null
    attempt: number
  }>({ loading: false, data: null, error: null, attempt: 0 })
  const cancelled = useRef(false)

  const run = useCallback(async () => {
    if (cancelled.current) return
    setState((s) => ({ ...s, loading: true, error: null, attempt: 0 }))
    let lastError: Error | null = null
    for (let attempt = 0; attempt < maxAttempts; attempt++) {
      if (cancelled.current) return
      try {
        const data = await fn()
        setState({ loading: false, data, error: null, attempt: attempt + 1 })
        return
      } catch (err) {
        lastError = err instanceof Error ? err : new Error(String(err))
        if (!shouldRetry(err) || attempt === maxAttempts - 1) break
        const delay = Math.min(baseDelayMs * Math.pow(2, attempt), maxDelayMs)
        setState((s) => ({ ...s, attempt: attempt + 1 }))
        await new Promise((r) => setTimeout(r, delay))
      }
    }
    setState({ loading: false, data: null, error: lastError, attempt: maxAttempts })
  }, [fn, maxAttempts, baseDelayMs, maxDelayMs, shouldRetry])

  useEffect(() => {
    return () => {
      cancelled.current = true
    }
  }, [])

  return { ...state, retry: run }
}

// ────────────────────────────────────────────────────────
// useAnnouncer: a11y 实时区域(屏幕阅读器友好)
// ────────────────────────────────────────────────────────
export function useAnnouncer() {
  const [message, setMessage] = useState('')
  const announce = useCallback((msg: string) => {
    setMessage(msg)
  }, [])
  // 5s 后清空,允许同一条消息再次播报
  useEffect(() => {
    if (!message) return
    const t = setTimeout(() => setMessage(''), 5000)
    return () => clearTimeout(t)
  }, [message])
  return { message, announce }
}

// ────────────────────────────────────────────────────────
// useDebounce: 搜索/输入防抖
// ────────────────────────────────────────────────────────
export function useDebounce<T>(value: T, delayMs: number = 300): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs)
    return () => clearTimeout(t)
  }, [value, delayMs])
  return debounced
}

// ────────────────────────────────────────────────────────
// useLocalStorage: 持久化到 localStorage(类型安全)
// ────────────────────────────────────────────────────────
export function useLocalStorage<T>(key: string, initialValue: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key)
      return raw ? (JSON.parse(raw) as T) : initialValue
    } catch {
      return initialValue
    }
  })
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(value))
    } catch {
      // 忽略存储满异常
    }
  }, [key, value])
  return [value, setValue] as const
}
