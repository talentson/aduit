/**
 * 通用 React 组件 - Round 65
 *
 * 提供:
 *  - SkipLink 跳转链接
 *  - LiveRegion 屏幕阅读器公告
 *  - PasswordStrength 密码强度条
 *  - AccessibleIcon 图标按钮
 */

import React, { useEffect, useRef, useState } from 'react'
import { a11y } from '../../utils/a11y'
import { passwordStrength } from '../../utils/validation'

// 跳转链接
export function SkipLink({ target = 'main-content', children = '跳到主要内容' }: { target?: string; children?: React.ReactNode }) {
  return (
    <a
      href={`#${target}`}
      onClick={(e) => {
        e.preventDefault()
        const el = document.getElementById(target)
        if (el) {
          el.tabIndex = -1
          el.focus()
        }
      }}
      style={{
        position: 'absolute',
        left: '-9999px',
        top: '8px',
        zIndex: 9999,
        padding: '8px 16px',
        background: '#1e40af',
        color: '#fff',
        textDecoration: 'none',
        borderRadius: '4px',
      }}
      onFocus={(e) => {
        e.currentTarget.style.left = '8px'
      }}
      onBlur={(e) => {
        e.currentTarget.style.left = '-9999px'
      }}
    >
      {children}
    </a>
  )
}

// 密码强度条
export function PasswordStrength({ password }: { password: string }) {
  const { score, label, suggestions } = passwordStrength(password)
  if (!password) return null
  const colors = ['#dc2626', '#f59e0b', '#facc15', '#84cc16', '#10b981']
  return (
    <div style={{ marginTop: 4 }} aria-live="polite">
      <div style={{ display: 'flex', gap: 4, marginBottom: 4 }}>
        {[0, 1, 2, 3, 4].map((i) => (
          <div
            key={i}
            style={{
              flex: 1,
              height: 4,
              borderRadius: 2,
              background: i < score ? colors[score] : '#e5e7eb',
              transition: 'background 0.2s',
            }}
          />
        ))}
      </div>
      <div style={{ fontSize: 12, color: colors[score] }}>
        强度: <strong>{label}</strong>
      </div>
      {suggestions.length > 0 && (
        <ul style={{ fontSize: 12, color: '#6b7280', margin: '4px 0 0 16px', padding: 0 }}>
          {suggestions.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

// 加载占位 (骨架屏片段)
export function Skeleton({
  width = '100%',
  height = 16,
  count = 1,
  gap = 8,
  circle = false,
}: {
  width?: number | string
  height?: number | string
  count?: number
  gap?: number
  circle?: boolean
}) {
  return (
    <div aria-hidden="true" style={{ display: 'flex', flexDirection: 'column', gap }}>
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="skeleton-shimmer"
          style={{
            width,
            height,
            borderRadius: circle ? '50%' : 4,
            background: '#e5e7eb',
          }}
        />
      ))}
    </div>
  )
}

// 计时器 hook
export function useStopwatch(autoStart = true) {
  const [elapsed, setElapsed] = useState(0)
  const [running, setRunning] = useState(autoStart)
  const startRef = useRef<number>(Date.now())
  const rafRef = useRef<number | null>(null)

  useEffect(() => {
    if (!running) return
    const tick = () => {
      setElapsed(Date.now() - startRef.current)
      rafRef.current = requestAnimationFrame(tick)
    }
    rafRef.current = requestAnimationFrame(tick)
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current)
    }
  }, [running])

  return {
    elapsed,
    running,
    start: () => {
      startRef.current = Date.now()
      setElapsed(0)
      setRunning(true)
    },
    pause: () => setRunning(false),
    reset: () => {
      startRef.current = Date.now()
      setElapsed(0)
    },
  }
}

// 倒计时 hook
export function useCountdown(target: Date | number) {
  const targetMs = typeof target === 'number' ? target : target.getTime()
  const [remaining, setRemaining] = useState(() => Math.max(0, targetMs - Date.now()))

  useEffect(() => {
    const tick = () => setRemaining(Math.max(0, targetMs - Date.now()))
    tick()
    const id = setInterval(tick, 1000)
    return () => clearInterval(id)
  }, [targetMs])

  return {
    remaining,
    expired: remaining === 0,
    hours: Math.floor(remaining / 3_600_000),
    minutes: Math.floor((remaining / 60_000) % 60),
    seconds: Math.floor((remaining / 1000) % 60),
  }
}

// 键盘快捷键 hook
export function useHotkey(key: string, callback: (e: KeyboardEvent) => void, options: {
  ctrl?: boolean
  shift?: boolean
  alt?: boolean
  meta?: boolean
  preventDefault?: boolean
} = {}) {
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

// 屏幕阅读器公告 hook
export function useAnnouncer() {
  return {
    announce: (msg: string, priority: 'polite' | 'assertive' = 'polite') =>
      a11y.announce(msg, priority),
  }
}
