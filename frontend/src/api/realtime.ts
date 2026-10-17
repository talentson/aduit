// R187: 实时推送 API 客户端(SSE + WebSocket)
// 与后端 app/api/realtime.py 对应

import type { AxiosInstance } from 'axios'

export interface RealtimeMessage<T = unknown> {
  type: string
  data?: T
  msg_id?: string
  ts?: number
}

export interface TaskProgressEvent {
  task_id: string
  progress: number
  message: string
  ts: number
}

export interface TaskCompletionEvent {
  task_id: string
  status: 'completed' | 'failed'
  result?: unknown
  ts: number
}

export interface SSEOptions {
  /** 自定义 baseUrl,默认使用 api 的 baseURL */
  baseUrl?: string
  /** 重连间隔(毫秒),默认 3000 */
  reconnectMs?: number
  /** 最大重试次数,0 表示无限,默认 10 */
  maxRetries?: number
  /** 认证token(必填) */
  token?: string
  /** 错误回调 */
  onError?: (err: Event) => void
  /** 连接状态变化 */
  onStatusChange?: (status: 'connecting' | 'open' | 'closed') => void
}

export type SSEHandler<T = unknown> = (msg: RealtimeMessage<T>) => void

/** SSE 订阅句柄,用于取消订阅。 */
export interface SSESubscription {
  close: () => void
  readonly status: 'connecting' | 'open' | 'closed'
}

function resolveBaseURL(baseUrl?: string): string {
  if (baseUrl) return baseUrl.replace(/\/$/, '')
  return (
    import.meta.env?.VITE_API_BASE_URL || '/api/v1'
  ).replace(/\/$/, '')
}

/**
 * 订阅 SSE 频道
 *
 * @example
 * const sub = subscribeSSE('tasks', (msg) => {
 *   if (msg.type === 'task_progress') console.log(msg.data)
 * })
 * // 之后取消订阅
 * sub.close()
 */
export function subscribeSSE<T = unknown>(
  channel: string = 'default',
  onMessage: SSEHandler<T>,
  options: SSEOptions = {},
): SSESubscription {
  const base = resolveBaseURL(options.baseUrl)
  const token = options.token || ''
  const sep = channel.includes('?') ? '&' : '?'
  const url = `${base}/realtime/sse/${encodeURIComponent(channel)}${sep}token=${encodeURIComponent(token)}`

  let es: EventSource | null = null
  let retryCount = 0
  let closed = false
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  const reconnectMs = options.reconnectMs ?? 3000
  const maxRetries = options.maxRetries ?? 10

  const setStatus = (s: SSESubscription['status']) => {
    if (options.onStatusChange) options.onStatusChange(s)
  }

  const connect = () => {
    if (closed) return
    setStatus('connecting')
    es = new EventSource(url, { withCredentials: false })

    es.onopen = () => {
      retryCount = 0
      setStatus('open')
    }

    es.onmessage = (e) => {
      try {
        const parsed = JSON.parse(e.data) as RealtimeMessage<T>
        onMessage(parsed)
      } catch {
        onMessage({ type: 'message', data: e.data as unknown as T })
      }
    }

    // 处理自定义事件
    const customEvents = [
      'connected',
      'heartbeat',
      'task_progress',
      'task_completed',
    ]
    customEvents.forEach((evt) => {
      es!.addEventListener(evt, (e: MessageEvent) => {
        try {
          const parsed = JSON.parse(e.data) as RealtimeMessage<T>
          onMessage({ ...parsed, type: evt })
        } catch {
          onMessage({ type: evt, data: e.data as unknown as T })
        }
      })
    })

    es.onerror = (err) => {
      setStatus('closed')
      if (options.onError) options.onError(err)
      if (es) {
        es.close()
        es = null
      }
      if (closed) return
      retryCount++
      if (maxRetries > 0 && retryCount > maxRetries) {
        closed = true
        return
      }
      // 指数退避
      const delay = Math.min(reconnectMs * Math.pow(2, retryCount - 1), 30_000)
      reconnectTimer = setTimeout(connect, delay)
    }
  }

  connect()

  return {
    close: () => {
      closed = true
      if (reconnectTimer) clearTimeout(reconnectTimer)
      if (es) {
        es.close()
        es = null
      }
      setStatus('closed')
    },
    get status(): SSESubscription['status'] {
      if (closed) return 'closed'
      if (es && es.readyState === EventSource.OPEN) return 'open'
      return 'connecting'
    },
  }
}

/** WebSocket 连接句柄 */
export interface WSConnection {
  send: (msg: RealtimeMessage) => void
  close: () => void
  readonly readyState: 'connecting' | 'open' | 'closing' | 'closed'
  onMessage: (handler: (msg: RealtimeMessage) => void) => () => void
  onStatusChange: (handler: (s: WSConnection['readyState']) => void) => () => void
}

/**
 * 建立 WebSocket 连接
 *
 * @example
 * const conn = connectWS()
 * conn.onMessage((msg) => console.log(msg))
 * conn.send({ type: 'join_room', data: { room: 'task:abc' } })
 */
export function connectWS(
  path: string = '/realtime/ws',
  options: { baseUrl?: string; token?: string } = {},
): WSConnection {
  const base = resolveBaseURL(options.baseUrl)
  const token = options.token || ''
  let wsBase: string
  if (typeof window !== 'undefined') {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    if (base.startsWith('http')) {
      wsBase = base.replace(/^https?:/, protocol === 'wss:' ? 'wss:' : 'ws:')
    } else {
      wsBase = `${protocol}//${window.location.host}${base}`
    }
  } else {
    wsBase = `ws://localhost${base}`
  }

  const separator = path.includes('?') ? '&' : '?'
  const ws = new WebSocket(`${wsBase}${path}${separator}token=${encodeURIComponent(token)}`)
  const messageHandlers = new Set<(msg: RealtimeMessage) => void>()
  const statusHandlers = new Set<(s: WSConnection['readyState']) => void>()

  const notifyStatus = () => {
    const s: WSConnection['readyState'] =
      ws.readyState === 0
        ? 'connecting'
        : ws.readyState === 1
        ? 'open'
        : ws.readyState === 2
        ? 'closing'
        : 'closed'
    statusHandlers.forEach((h) => h(s))
  }

  ws.onmessage = (e) => {
    try {
      const parsed = JSON.parse(e.data) as RealtimeMessage
      messageHandlers.forEach((h) => h(parsed))
    } catch {
      messageHandlers.forEach((h) =>
        h({ type: 'raw', data: e.data as unknown }),
      )
    }
  }

  ws.onopen = notifyStatus
  ws.onclose = notifyStatus
  ws.onerror = notifyStatus

  return {
    send: (msg: RealtimeMessage) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(msg))
      }
    },
    close: () => {
      try {
        ws.close()
      } catch {
        /* noop */
      }
    },
    get readyState(): WSConnection['readyState'] {
      if (ws.readyState === 0) return 'connecting'
      if (ws.readyState === 1) return 'open'
      if (ws.readyState === 2) return 'closing'
      return 'closed'
    },
    onMessage: (handler) => {
      messageHandlers.add(handler)
      return () => messageHandlers.delete(handler)
    },
    onStatusChange: (handler) => {
      statusHandlers.add(handler)
      return () => statusHandlers.delete(handler)
    },
  }
}

/** 任务进度订阅(基于 SSE) */
export function subscribeTaskProgress(
  taskId: string,
  onProgress: (e: TaskProgressEvent) => void,
  onComplete?: (e: TaskCompletionEvent) => void,
  options: SSEOptions = {},
): SSESubscription {
  return subscribeSSE(
    `task:${taskId}`,
    (msg) => {
      if (msg.type === 'task_progress' && msg.data) {
        onProgress(msg.data as TaskProgressEvent)
      } else if (msg.type === 'task_completed' && msg.data && onComplete) {
        onComplete(msg.data as TaskCompletionEvent)
      }
    },
    options,
  )
}

/** realtime API 对象 - 兼容旧版调用方式 */
export const realtimeAPI = {
  /** 获取实时统计 */
  getStats: (apiClient: AxiosInstance) =>
    apiClient.get<{
      sse: { messages_published: number; active_subscribers: number; channels: string[] }
      ws: {
        messages_sent: number
        messages_received: number
        active_connections: number
        rooms: Record<string, number>
      }
    }>('/realtime/stats'),

  /** 主动发布消息(管理员) */
  publish: (
    apiClient: AxiosInstance,
    payload: { channel: string; event?: string; data: unknown },
  ) => apiClient.post<{ sent: number; channel: string }>('/realtime/publish', payload),

  /** 广播到房间 */
  broadcast: (
    apiClient: AxiosInstance,
    payload: { room: string; type: string; data: unknown },
  ) => apiClient.post<{ sent: number; room: string }>('/realtime/broadcast', payload),
}

export default {
  subscribeSSE,
  subscribeTaskProgress,
  connectWS,
  realtimeAPI,
}
