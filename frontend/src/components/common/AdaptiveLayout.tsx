/**
 * 响应式布局组件 - Round 102
 *
 * 提供:
 *  - AdaptiveLayout 设备自适应容器
 *  - ResponsiveTable 响应式表格
 *  - MobileNav 移动端底部导航
 *  - DrawerNavigation 抽屉导航
 *  - AdaptiveGrid 自适应网格
 */

import React, { useEffect, useState, useCallback } from 'react'
import { useDeviceType, useOrientation, useIsTouchDevice, useSafeAreaInsets } from '../../hooks/adaptive'

// ─── 自适应布局 ───
export interface AdaptiveLayoutProps {
  mobile?: React.ReactNode
  tablet?: React.ReactNode
  desktop?: React.ReactNode
  fallback?: React.ReactNode
}

export function AdaptiveLayout({ mobile, tablet, desktop, fallback }: AdaptiveLayoutProps) {
  const device = useDeviceType()
  if (device === 'mobile' && mobile) return <>{mobile}</>
  if (device === 'tablet' && tablet) return <>{tablet}</>
  if (device === 'desktop' && desktop) return <>{desktop}</>
  return <>{fallback || desktop || tablet || mobile}</>
}

// ─── 响应式表格 ───
export interface ResponsiveTableProps<T> {
  data: T[]
  columns: Array<{
    key: keyof T | string
    title: string
    render?: (row: T) => React.ReactNode
    width?: string
    priority?: number  // 0-10,越高在窄屏越优先保留
  }>
  rowKey: (row: T) => string
  onRowClick?: (row: T) => void
  emptyText?: string
  compact?: boolean
}

export function ResponsiveTable<T>({
  data,
  columns,
  rowKey,
  onRowClick,
  emptyText = '暂无数据',
  compact = false,
}: ResponsiveTableProps<T>) {
  const device = useDeviceType()
  const orientation = useOrientation()
  const isMobile = device === 'mobile' || (device === 'tablet' && orientation === 'portrait')

  // 窄屏只显示 priority >= 5 的列,以及前 3 列
  const visibleColumns = isMobile
    ? columns
        .filter((c) => (c.priority ?? 5) >= 5)
        .slice(0, 3)
    : columns

  if (data.length === 0) {
    return <div className="responsive-table-empty">{emptyText}</div>
  }

  if (isMobile) {
    // 卡片式
    return (
      <div className="responsive-cards">
        {data.map((row) => (
          <div
            key={rowKey(row)}
            className={`responsive-card ${onRowClick ? 'clickable' : ''}`}
            onClick={() => onRowClick?.(row)}
            role={onRowClick ? 'button' : undefined}
            tabIndex={onRowClick ? 0 : undefined}
            onKeyDown={(e) => {
              if (onRowClick && (e.key === 'Enter' || e.key === ' ')) {
                e.preventDefault()
                onRowClick(row)
              }
            }}
          >
            {visibleColumns.map((col) => (
              <div key={String(col.key)} className="responsive-card-row">
                <span className="responsive-card-label">{col.title}</span>
                <span className="responsive-card-value">
                  {col.render ? col.render(row) : String((row as any)[col.key] ?? '')}
                </span>
              </div>
            ))}
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="responsive-table-wrap">
      <table className={`responsive-table ${compact ? 'compact' : ''}`}>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={String(col.key)} style={col.width ? { width: col.width } : undefined}>
                {col.title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={() => onRowClick?.(row)}
              className={onRowClick ? 'clickable' : undefined}
            >
              {columns.map((col) => (
                <td key={String(col.key)}>
                  {col.render ? col.render(row) : String((row as any)[col.key] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ─── 移动端底部 Tab Bar ───
export interface TabItem {
  key: string
  label: string
  icon: React.ReactNode
  badge?: number | string
}

export interface MobileNavProps {
  items: TabItem[]
  activeKey: string
  onChange: (key: string) => void
}

export function MobileNav({ items, activeKey, onChange }: MobileNavProps) {
  const insets = useSafeAreaInsets()
  return (
    <nav
      className="mobile-nav"
      role="navigation"
      aria-label="主导航"
      style={{ paddingBottom: Math.max(insets.bottom, 8) }}
    >
      {items.map((item) => (
        <button
          key={item.key}
          type="button"
          className={`mobile-nav-item ${activeKey === item.key ? 'active' : ''}`}
          onClick={() => onChange(item.key)}
          aria-current={activeKey === item.key ? 'page' : undefined}
          aria-label={item.label}
        >
          <span className="mobile-nav-icon">{item.icon}</span>
          <span className="mobile-nav-label">{item.label}</span>
          {item.badge !== undefined && (
            <span className="mobile-nav-badge" aria-label={`${item.badge} 条未读`}>
              {item.badge}
            </span>
          )}
        </button>
      ))}
    </nav>
  )
}

// ─── 抽屉导航 ───
export interface DrawerNavigationProps {
  open: boolean
  onClose: () => void
  children: React.ReactNode
  side?: 'left' | 'right' | 'bottom'
  title?: string
}

export function DrawerNavigation({ open, onClose, children, side = 'left', title }: DrawerNavigationProps) {
  const device = useDeviceType()
  const isTouch = useIsTouchDevice()
  const insets = useSafeAreaInsets()

  useEffect(() => {
    if (open) {
      document.body.style.overflow = 'hidden'
      return () => {
        document.body.style.overflow = ''
      }
    }
  }, [open])

  const handleKey = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    },
    [onClose]
  )

  if (!open) return null

  const isBottom = side === 'bottom' || (device === 'mobile' && side === 'right')

  return (
    <div
      className={`drawer-mask ${isTouch ? 'touch' : ''}`}
      onClick={onClose}
      onKeyDown={handleKey}
      role="dialog"
      aria-modal="true"
      aria-label={title || '导航菜单'}
    >
      <div
        className={`drawer drawer-${side} ${isBottom ? 'drawer-bottom' : ''}`}
        onClick={(e) => e.stopPropagation()}
        style={isBottom ? { paddingBottom: insets.bottom } : undefined}
      >
        {title && <div className="drawer-header">{title}</div>}
        <div className="drawer-body">{children}</div>
      </div>
    </div>
  )
}

// ─── 自适应网格 ───
export interface AdaptiveGridProps {
  minItemWidth: number
  gap?: number
  children: React.ReactNode
  className?: string
}

export function AdaptiveGrid({ minItemWidth, gap = 16, children, className }: AdaptiveGridProps) {
  return (
    <div
      className={`adaptive-grid ${className || ''}`}
      style={{
        display: 'grid',
        gridTemplateColumns: `repeat(auto-fit, minmax(${minItemWidth}px, 1fr))`,
        gap,
      }}
    >
      {children}
    </div>
  )
}

// ─── 平板分栏布局 ───
export interface SplitViewProps {
  master: React.ReactNode
  detail: React.ReactNode
  masterWidth?: string
}

export function SplitView({ master, detail, masterWidth = '320px' }: SplitViewProps) {
  const device = useDeviceType()
  const orientation = useOrientation()
  if (device === 'mobile') {
    return <>{detail}</>
  }
  if (device === 'tablet' && orientation === 'portrait') {
    return (
      <div className="split-view-vertical">
        <div className="split-master">{master}</div>
        <div className="split-detail">{detail}</div>
      </div>
    )
  }
  return (
    <div className="split-view-horizontal" style={{ gridTemplateColumns: `${masterWidth} 1fr` }}>
      <div className="split-master">{master}</div>
      <div className="split-detail">{detail}</div>
    </div>
  )
}

// ─── 工具:键盘/触屏自动适配按钮尺寸 ───
export interface AdaptiveButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  size?: 'small' | 'medium' | 'large'
}

export function AdaptiveButton({ size = 'medium', className, ...rest }: AdaptiveButtonProps) {
  const isTouch = useIsTouchDevice()
  const minSize = isTouch ? 44 : 32
  return (
    <button
      {...rest}
      className={`adaptive-button ${size} ${className || ''}`}
      style={{ minWidth: minSize, minHeight: minSize }}
    />
  )
}
