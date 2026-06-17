/**
 * 指标仪表盘组件 - Round 69
 *
 * 提供数字滚动、迷你折线、迷你柱状等可视化元素
 */
import React, { useEffect, useState } from 'react'

export function AnimatedNumber({
  value,
  duration = 600,
  formatter = (v: number) => v.toLocaleString('zh-CN'),
  className,
}: {
  value: number
  duration?: number
  formatter?: (v: number) => string
  className?: string
}) {
  const [display, setDisplay] = useState(value)
  useEffect(() => {
    const start = display
    const delta = value - start
    if (delta === 0) return
    const startTime = performance.now()
    const tick = (now: number) => {
      const elapsed = now - startTime
      const t = Math.min(1, elapsed / duration)
      const ease = 1 - Math.pow(1 - t, 3)
      setDisplay(start + delta * ease)
      if (t < 1) requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  }, [value])

  return <span className={className}>{formatter(display)}</span>
}

export function MiniSparkline({
  data,
  width = 60,
  height = 20,
  color = '#1e40af',
  fillOpacity = 0.1,
}: {
  data: number[]
  width?: number
  height?: number
  color?: string
  fillOpacity?: number
}) {
  if (data.length < 2) return null
  const min = Math.min(...data)
  const max = Math.max(...data)
  const range = max - min || 1
  const stepX = width / (data.length - 1)
  const points = data
    .map((v, i) => `${i * stepX},${height - ((v - min) / range) * (height - 4) - 2}`)
    .join(' ')
  const area = `0,${height} ${points} ${(data.length - 1) * stepX},${height}`
  return (
    <svg width={width} height={height} aria-hidden="true">
      <polygon points={area} fill={color} fillOpacity={fillOpacity} />
      <polyline points={points} fill="none" stroke={color} strokeWidth={1.5} />
    </svg>
  )
}

export function MiniBars({
  data,
  width = 60,
  height = 20,
  color = '#1e40af',
}: {
  data: number[]
  width?: number
  height?: number
  color?: string
}) {
  if (data.length === 0) return null
  const max = Math.max(...data)
  const barWidth = width / data.length - 1
  return (
    <svg width={width} height={height} aria-hidden="true">
      {data.map((v, i) => {
        const h = (v / max) * (height - 2)
        return (
          <rect
            key={i}
            x={i * (barWidth + 1)}
            y={height - h - 1}
            width={barWidth}
            height={h}
            fill={color}
            opacity={0.7}
          />
        )
      })}
    </svg>
  )
}

export function ProgressBar({
  percent,
  height = 8,
  color = '#1e40af',
  showLabel = false,
  className,
}: {
  percent: number
  height?: number
  color?: string
  showLabel?: boolean
  className?: string
}) {
  const p = Math.max(0, Math.min(100, percent))
  return (
    <div className={className} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div
        style={{
          flex: 1,
          height,
          background: '#e5e7eb',
          borderRadius: height / 2,
          overflow: 'hidden',
        }}
        role="progressbar"
        aria-valuenow={p}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          style={{
            width: `${p}%`,
            height: '100%',
            background: color,
            transition: 'width 0.3s ease',
            borderRadius: height / 2,
          }}
        />
      </div>
      {showLabel && (
        <span style={{ fontSize: 12, color: '#6b7280', minWidth: 36, textAlign: 'right' }}>
          {p.toFixed(0)}%
        </span>
      )}
    </div>
  )
}

export function StatusDot({
  status,
  label,
  size = 8,
}: {
  status: 'ok' | 'warn' | 'error' | 'idle'
  label?: string
  size?: number
}) {
  const colors: Record<string, string> = {
    ok: '#10b981',
    warn: '#f59e0b',
    error: '#dc2626',
    idle: '#9ca3af',
  }
  const c = colors[status] || colors.idle
  return (
    <span
      style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
      aria-label={label || status}
    >
      <span
        style={{
          width: size,
          height: size,
          borderRadius: '50%',
          background: c,
          display: 'inline-block',
        }}
        aria-hidden="true"
      />
      {label && <span style={{ fontSize: 12, color: '#374151' }}>{label}</span>}
    </span>
  )
}

export function RiskBadge({ level }: { level: 'low' | 'medium' | 'high' | 'critical' | string }) {
  const map: Record<string, { bg: string; fg: string; label: string }> = {
    low: { bg: '#d1fae5', fg: '#065f46', label: '低' },
    medium: { bg: '#fef3c7', fg: '#92400e', label: '中' },
    high: { bg: '#fee2e2', fg: '#991b1b', label: '高' },
    critical: { bg: '#7f1d1d', fg: '#fff', label: '严重' },
    minimal: { bg: '#d1fae5', fg: '#065f46', label: '极低' },
  }
  const style = map[level] || { bg: '#e5e7eb', fg: '#374151', label: level }
  return (
    <span
      style={{
        display: 'inline-block',
        padding: '2px 8px',
        background: style.bg,
        color: style.fg,
        borderRadius: 12,
        fontSize: 12,
        fontWeight: 500,
      }}
    >
      {style.label}
    </span>
  )
}
