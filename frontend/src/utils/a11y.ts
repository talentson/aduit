/**
 * 无障碍 (a11y) 工具 - Round 62
 *
 * 涵盖:
 *  - 键盘焦点管理
 *  - 屏幕阅读器公告 (aria-live)
 *  - 焦点陷阱
 *  - 跳转链接
 *  - 颜色对比度检测
 */

/**
 * 屏幕阅读器公告
 */
class A11yAnnouncer {
  private politeEl: HTMLElement | null = null
  private assertiveEl: HTMLElement | null = null

  private ensureElements() {
    if (this.politeEl && this.assertiveEl) return
    if (typeof document === 'undefined') return
    this.politeEl = document.getElementById('a11y-announcer-polite')
    if (!this.politeEl) {
      this.politeEl = document.createElement('div')
      this.politeEl.id = 'a11y-announcer-polite'
      this.politeEl.setAttribute('aria-live', 'polite')
      this.politeEl.setAttribute('aria-atomic', 'true')
      this.politeEl.style.position = 'absolute'
      this.politeEl.style.left = '-9999px'
      this.politeEl.style.width = '1px'
      this.politeEl.style.height = '1px'
      this.politeEl.style.overflow = 'hidden'
      document.body.appendChild(this.politeEl)
    }
    this.assertiveEl = document.getElementById('a11y-announcer-assertive')
    if (!this.assertiveEl) {
      this.assertiveEl = document.createElement('div')
      this.assertiveEl.id = 'a11y-announcer-assertive'
      this.assertiveEl.setAttribute('aria-live', 'assertive')
      this.assertiveEl.setAttribute('aria-atomic', 'true')
      this.assertiveEl.style.position = 'absolute'
      this.assertiveEl.style.left = '-9999px'
      this.assertiveEl.style.width = '1px'
      this.assertiveEl.style.height = '1px'
      this.assertiveEl.style.overflow = 'hidden'
      document.body.appendChild(this.assertiveEl)
    }
  }

  announce(message: string, priority: 'polite' | 'assertive' = 'polite') {
    this.ensureElements()
    const el = priority === 'assertive' ? this.assertiveEl : this.politeEl
    if (!el) return
    // 先清空,确保重复消息也能被读出
    el.textContent = ''
    setTimeout(() => {
      if (el) el.textContent = message
    }, 50)
  }
}

export const a11y = new A11yAnnouncer()

/**
 * 计算两个颜色之间的对比度 (WCAG)
 * @returns 0-21 之间的数字,越大表示对比越强
 */
export function colorContrast(fg: string, bg: string): number {
  const lum1 = relativeLuminance(fg)
  const lum2 = relativeLuminance(bg)
  const lighter = Math.max(lum1, lum2)
  const darker = Math.min(lum1, lum2)
  return (lighter + 0.05) / (darker + 0.05)
}

function relativeLuminance(color: string): number {
  const rgb = parseColor(color)
  if (!rgb) return 0
  const [r0, g0, b0] = rgb
  const r = r0 / 255
  const g = g0 / 255
  const b = b0 / 255
  const toLinear = (c: number) => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4))
  return 0.2126 * toLinear(r) + 0.7152 * toLinear(g) + 0.0722 * toLinear(b)
}

function parseColor(color: string): [number, number, number] | null {
  // 处理 #RRGGBB 或 #RGB
  if (color.startsWith('#')) {
    let hex = color.slice(1)
    if (hex.length === 3) {
      hex = hex.split('').map(c => c + c).join('')
    }
    if (hex.length === 6) {
      const r = parseInt(hex.slice(0, 2), 16)
      const g = parseInt(hex.slice(2, 4), 16)
      const b = parseInt(hex.slice(4, 6), 16)
      return [r, g, b]
    }
  }
  // 处理 rgb(r, g, b)
  const m = color.match(/rgb\((\d+),\s*(\d+),\s*(\d+)\)/)
  if (m && m[1] && m[2] && m[3]) {
    return [parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10)]
  }
  return null
}

/**
 * 判断 WCAG 等级 (AA=4.5, AAA=7)
 */
export function wcagLevel(contrast: number): 'AAA' | 'AA' | 'fail' {
  if (contrast >= 7) return 'AAA'
  if (contrast >= 4.5) return 'AA'
  return 'fail'
}

/**
 * 焦点陷阱 - 用于模态对话框
 */
export function trapFocus(container: HTMLElement, returnFocusTo: HTMLElement | null = null) {
  const focusableSelector = [
    'a[href]',
    'button:not([disabled])',
    'textarea:not([disabled])',
    'input:not([disabled])',
    'select:not([disabled])',
    '[tabindex]:not([tabindex="-1"])',
  ].join(',')

  const focusable = Array.from(
    container.querySelectorAll<HTMLElement>(focusableSelector)
  ).filter(el => !el.hasAttribute('aria-hidden'))

  if (focusable.length === 0) return () => {}

  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (!first || !last) return () => {}
  const previousActive = document.activeElement as HTMLElement

  // 立即聚焦第一个
  first.focus()

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== 'Tab') return
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault()
      last.focus()
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault()
      first.focus()
    }
  }
  document.addEventListener('keydown', onKeyDown)

  return () => {
    document.removeEventListener('keydown', onKeyDown)
    const target = returnFocusTo || previousActive
    if (target && typeof target.focus === 'function') {
      target.focus()
    }
  }
}

/**
 * 跳过到主要内容
 */
export function skipToContent(contentId = 'main-content') {
  const el = document.getElementById(contentId)
  if (el) {
    el.tabIndex = -1
    el.focus()
    el.scrollIntoView({ behavior: 'smooth' })
  }
}

/**
 * 处理 ESC 键
 */
export function onEscape(callback: () => void): () => void {
  const handler = (e: KeyboardEvent) => {
    if (e.key === 'Escape') callback()
  }
  document.addEventListener('keydown', handler)
  return () => document.removeEventListener('keydown', handler)
}
