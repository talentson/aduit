/**
 * 性能优化工具 - Round 64
 *
 * 涵盖:
 *  - 内存化 memoize
 *  - 虚拟列表计算
 *  - 懒加载图片
 *  - 长任务调度
 */

export function memoize<Args extends any[], R>(
  fn: (...args: Args) => R,
  keyFn?: (...args: Args) => string
): (...args: Args) => R {
  const cache = new Map<string, R>()
  return function (...args: Args): R {
    const key = keyFn ? keyFn(...args) : JSON.stringify(args)
    if (cache.has(key)) {
      return cache.get(key) as R
    }
    const result = fn(...args)
    cache.set(key, result)
    return result
  }
}

export function memoizeWithLimit<Args extends any[], R>(
  fn: (...args: Args) => R,
  limit: number,
  keyFn?: (...args: Args) => string
): (...args: Args) => R {
  const cache = new Map<string, R>()
  return function (...args: Args): R {
    const key = keyFn ? keyFn(...args) : JSON.stringify(args)
    if (cache.has(key)) {
      // LRU
      const value = cache.get(key)!
      cache.delete(key)
      cache.set(key, value)
      return value
    }
    const result = fn(...args)
    if (cache.size >= limit) {
      const first = cache.keys().next().value
      if (first !== undefined) cache.delete(first)
    }
    cache.set(key, result)
    return result
  }
}

/**
 * 调度长任务到浏览器空闲时间
 */
export function scheduleIdleTask(
  callback: () => void,
  options?: { timeout?: number }
): number {
  if (typeof window === 'undefined') return 0
  const w = window as any
  if (typeof w.requestIdleCallback === 'function') {
    return w.requestIdleCallback(callback, options) as number
  }
  return setTimeout(callback, options?.timeout ?? 100) as unknown as number
}

/**
 * 取消 idle 任务
 */
export function cancelIdleTask(id: number): void {
  if (typeof window === 'undefined') return
  const w = window as any
  if (typeof w.cancelIdleCallback === 'function') {
    w.cancelIdleCallback(id)
  } else {
    clearTimeout(id)
  }
}

/**
 * 虚拟滚动辅助 - 视口内条目范围计算
 */
export function virtualRange(
  scrollTop: number,
  itemHeight: number,
  viewportHeight: number,
  total: number,
  overscan = 5
): { start: number; end: number } {
  const start = Math.max(0, Math.floor(scrollTop / itemHeight) - overscan)
  const visibleCount = Math.ceil(viewportHeight / itemHeight) + overscan * 2
  const end = Math.min(total, start + visibleCount)
  return { start, end }
}

/**
 * 懒加载图片
 */
export function lazyLoadImage(img: HTMLImageElement, src: string): void {
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          img.src = src
          io.disconnect()
        }
      }
    })
    io.observe(img)
  } else {
    img.src = src
  }
}

/**
 * 创建一个性能计时器
 */
export function createTimer(label: string) {
  const start = performance.now()
  return {
    elapsed: () => performance.now() - start,
    log: (msg = '') => console.log(`[${label}] ${msg}${performance.now() - start}ms`),
    end: (msg = '') => {
      const dur = performance.now() - start
      console.log(`[${label}] ${msg} ${dur.toFixed(2)}ms`)
      return dur
    },
  }
}

/**
 * 同步防抖 - 立即执行,后续调用在窗口期内被抑制
 */
export function leadingDebounce<T extends (...args: any[]) => any>(
  fn: T,
  delay: number
): (...args: Parameters<T>) => void {
  let timer: ReturnType<typeof setTimeout> | null = null
  let called = false
  return function (this: any, ...args: Parameters<T>) {
    if (!called) {
      fn.apply(this, args)
      called = true
      setTimeout(() => {
        called = false
      }, delay)
      return
    }
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => fn.apply(this, args), delay)
  }
}
