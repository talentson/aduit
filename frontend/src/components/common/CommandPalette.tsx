/**
 * 命令面板 - Round 68
 *
 * 全局可用的 ⌘K 搜索/命令入口
 */
import React, { useEffect, useState, useRef, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useHotkey } from '../../hooks'
import { useOnClickOutside } from '../../hooks'

export interface CommandItem {
  id: string
  label: string
  description?: string
  group?: string
  keywords?: string[]
  shortcut?: string
  action: () => void | Promise<void>
  icon?: React.ReactNode
  disabled?: boolean
}

export function CommandPalette({
  items,
  placeholder = '搜索命令或页面...',
  hotkey = 'k',
}: {
  items: CommandItem[]
  placeholder?: string
  hotkey?: string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(0)
  const containerRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  useHotkey(hotkey, () => setOpen(o => !o), { ctrl: true })
  useOnClickOutside(containerRef, () => setOpen(false), open)

  // 过滤
  const filtered = useMemo(() => {
    if (!query.trim()) return items
    const q = query.toLowerCase()
    return items.filter(item => {
      const text = `${item.label} ${item.description || ''} ${(item.keywords || []).join(' ')}`.toLowerCase()
      return text.includes(q)
    })
  }, [items, query])

  // 分组
  const grouped = useMemo(() => {
    const map: Record<string, CommandItem[]> = {}
    for (const item of filtered) {
      const g = item.group || '常用'
      if (!map[g]) map[g] = []
      map[g].push(item)
    }
    return map
  }, [filtered])

  // 键盘导航
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setSelected(s => Math.min(filtered.length - 1, s + 1))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setSelected(s => Math.max(0, s - 1))
      } else if (e.key === 'Enter') {
        e.preventDefault()
        const item = filtered[selected]
        if (item && !item.disabled) {
          item.action()
          setOpen(false)
        }
      } else if (e.key === 'Escape') {
        setOpen(false)
      }
    }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [open, filtered, selected])

  // 打开时聚焦输入框
  useEffect(() => {
    if (open) {
      setQuery('')
      setSelected(0)
      setTimeout(() => inputRef.current?.focus(), 0)
    }
  }, [open])

  if (!open) return null

  let flatIndex = -1

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="命令面板"
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.5)',
        zIndex: 9999,
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'center',
        paddingTop: 80,
      }}
    >
      <div
        ref={containerRef}
        style={{
          width: '100%',
          maxWidth: 600,
          background: '#fff',
          borderRadius: 8,
          boxShadow: '0 10px 40px rgba(0,0,0,0.2)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          maxHeight: 480,
        }}
      >
        <input
          ref={inputRef}
          type="text"
          value={query}
          onChange={e => {
            setQuery(e.target.value)
            setSelected(0)
          }}
          placeholder={placeholder}
          aria-label="搜索"
          style={{
            padding: '12px 16px',
            border: 'none',
            outline: 'none',
            fontSize: 16,
            borderBottom: '1px solid #e5e7eb',
          }}
        />
        <div style={{ flex: 1, overflowY: 'auto' }}>
          {Object.keys(grouped).length === 0 && (
            <div style={{ padding: 24, textAlign: 'center', color: '#6b7280' }}>
              没有匹配的命令
            </div>
          )}
          {Object.entries(grouped).map(([group, groupItems]) => (
            <div key={group}>
              <div
                style={{
                  padding: '6px 16px',
                  fontSize: 12,
                  color: '#6b7280',
                  background: '#f9fafb',
                  fontWeight: 600,
                }}
              >
                {group}
              </div>
              {groupItems.map((item) => {
                flatIndex++
                const isSelected = flatIndex === selected
                return (
                  <div
                    key={item.id}
                    onClick={() => {
                      if (item.disabled) return
                      item.action()
                      setOpen(false)
                    }}
                    onMouseEnter={() => setSelected(flatIndex)}
                    style={{
                      padding: '10px 16px',
                      cursor: item.disabled ? 'not-allowed' : 'pointer',
                      background: isSelected ? '#eff6ff' : 'transparent',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      opacity: item.disabled ? 0.5 : 1,
                    }}
                    role="option"
                    aria-selected={isSelected}
                  >
                    {item.icon && <span style={{ width: 16 }}>{item.icon}</span>}
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: 14 }}>{item.label}</div>
                      {item.description && (
                        <div style={{ fontSize: 12, color: '#6b7280' }}>{item.description}</div>
                      )}
                    </div>
                    {item.shortcut && (
                      <kbd
                        style={{
                          fontSize: 11,
                          padding: '2px 6px',
                          background: '#f3f4f6',
                          borderRadius: 4,
                          border: '1px solid #e5e7eb',
                          fontFamily: 'monospace',
                        }}
                      >
                        {item.shortcut}
                      </kbd>
                    )}
                  </div>
                )
              })}
            </div>
          ))}
        </div>
        <div
          style={{
            padding: '6px 16px',
            borderTop: '1px solid #e5e7eb',
            fontSize: 11,
            color: '#6b7280',
            background: '#f9fafb',
            display: 'flex',
            gap: 12,
          }}
        >
          <span>↑↓ 选择</span>
          <span>Enter 执行</span>
          <span>Esc 关闭</span>
        </div>
      </div>
    </div>
  )
}
