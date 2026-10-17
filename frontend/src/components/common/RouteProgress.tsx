import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'

/**
 * 路由切换顶部加载进度条。
 * App 使用 BrowserRouter（非数据路由），没有 useNavigation 的 loading 状态，
 * 故监听 useLocation 的路径变化，在切换瞬间展示一段轻量顶栏反馈，
 * 避免用户在大页面跳转时“无响应”的错觉。自包含、无第三方依赖。
 */
export default function RouteProgress() {
  const location = useLocation()
  const [state, setState] = useState<{ visible: boolean; width: number }>({
    visible: false,
    width: 0,
  })
  const timers = useRef<number[]>([])

  useEffect(() => {
    // 清理上一次导航遗留的定时器
    timers.current.forEach((t) => window.clearTimeout(t))
    timers.current = []
    setState({ visible: true, width: 8 })

    const t1 = window.setTimeout(
      () => setState((s) => ({ ...s, width: 70 })),
      120,
    )
    const t2 = window.setTimeout(
      () => setState((s) => ({ ...s, width: 100 })),
      380,
    )
    const t3 = window.setTimeout(
      () => setState({ visible: false, width: 0 }),
      650,
    )
    timers.current.push(t1, t2, t3)

    return () => {
      timers.current.forEach((t) => window.clearTimeout(t))
      timers.current = []
    }
  }, [location.pathname])

  if (!state.visible) return null

  return (
    <div
      aria-hidden
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        height: 3,
        width: `${state.width}%`,
        background: 'linear-gradient(90deg, #1677ff, #69b1ff)',
        zIndex: 9999,
        pointerEvents: 'none',
        opacity: state.width >= 100 ? 0 : 1,
        transition: 'width 0.3s ease, opacity 0.25s ease',
        boxShadow: '0 0 8px rgba(22,119,255,0.6)',
      }}
    />
  )
}
