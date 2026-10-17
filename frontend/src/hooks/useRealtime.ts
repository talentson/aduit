// R187: React Hook for real-time data subscription
// 与后端 SSE/WebSocket 端点集成

import { useEffect, useRef, useState, useCallback } from 'react'
import { useAuthStore } from '../stores/auth'
import {
  subscribeSSE,
  subscribeTaskProgress,
  connectWS,
  type RealtimeMessage,
  type TaskProgressEvent,
  type TaskCompletionEvent,
  type SSEOptions,
  type WSConnection,
} from '../api/realtime'

/** 订阅 SSE 频道 */
export function useSSE<T = unknown>(
  channel: string = 'default',
  options: SSEOptions = {},
) {
  const [data, setData] = useState<RealtimeMessage<T> | null>(null)
  const [status, setStatus] = useState<'connecting' | 'open' | 'closed'>(
    'connecting',
  )
  const [error, setError] = useState<Event | null>(null)
  const subRef = useRef<{ close: () => void } | null>(null)
  const token = useAuthStore((s) => s.token)

  useEffect(() => {
    if (!token) {
      setStatus('closed')
      return
    }
    const sub = subscribeSSE<T>(
      channel,
      (msg) => {
        setData(msg)
        setError(null)
      },
      {
        ...options,
        token,
        onStatusChange: (s) => {
          setStatus(s)
          options.onStatusChange?.(s)
        },
        onError: (e) => {
          setError(e)
          options.onError?.(e)
        },
      },
    )
    subRef.current = sub
    return () => {
      sub.close()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channel, token])

  return { data, status, error }
}

/** 订阅任务进度 */
export function useTaskProgress(
  taskId: string | null,
  options: SSEOptions = {},
) {
  const [progress, setProgress] = useState<TaskProgressEvent | null>(null)
  const [completion, setCompletion] = useState<TaskCompletionEvent | null>(null)
  const [status, setStatus] = useState<'connecting' | 'open' | 'closed'>(
    'connecting',
  )
  const token = useAuthStore((s) => s.token)

  useEffect(() => {
    if (!taskId || !token) {
      setProgress(null)
      setCompletion(null)
      setStatus('closed')
      return
    }
    const sub = subscribeTaskProgress(
      taskId,
      (e) => {
        setProgress(e)
        setStatus('open')
      },
      (e) => {
        setCompletion(e)
        setStatus('closed')
      },
      {
        ...options,
        token,
        onStatusChange: (s) => {
          setStatus(s)
          options.onStatusChange?.(s)
        },
      },
    )
    return () => sub.close()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskId, token])

  return { progress, completion, status, isComplete: completion !== null }
}

/** WebSocket 连接 hook */
export function useWebSocket(
  path: string = '/realtime/ws',
  onMessage?: (msg: RealtimeMessage) => void,
) {
  const [conn, setConn] = useState<WSConnection | null>(null)
  const [status, setStatus] = useState<WSConnection['readyState']>(
    'connecting',
  )
  const onMessageRef = useRef(onMessage)
  onMessageRef.current = onMessage
  const token = useAuthStore((s) => s.token)

  useEffect(() => {
    if (!token) {
      setStatus('closed')
      return
    }
    const c = connectWS(path, { token })
    setConn(c)
    const unsubMsg = c.onMessage((msg) => {
      onMessageRef.current?.(msg)
    })
    const unsubStatus = c.onStatusChange((s) => setStatus(s))
    return () => {
      unsubMsg()
      unsubStatus()
      c.close()
    }
  }, [path, token])

  const send = useCallback(
    (msg: RealtimeMessage) => {
      conn?.send(msg)
    },
    [conn],
  )

  const joinRoom = useCallback(
    (room: string) => {
      conn?.send({ type: 'join_room', data: { room } })
    },
    [conn],
  )

  return { conn, status, send, joinRoom }
}

/** 全局任务进度 store(简单版) */
export function useGlobalTaskProgress() {
  const [tasks, setTasks] = useState<
    Record<
      string,
      { progress: number; message: string; status: 'running' | 'completed' | 'failed' }
    >
  >({})
  const token = useAuthStore((s) => s.token)

  useEffect(() => {
    if (!token) return
    const sub = subscribeSSE<{
      task_id: string
      progress?: number
      message?: string
      status?: string
    }>('tasks', (msg) => {
      if (msg.type === 'task_progress' && msg.data?.task_id) {
        setTasks((prev) => ({
          ...prev,
          [msg.data!.task_id]: {
            progress: msg.data!.progress ?? 0,
            message: msg.data!.message ?? '',
            status: 'running',
          },
        }))
      } else if (msg.type === 'task_completed' && msg.data?.task_id) {
        setTasks((prev) => ({
          ...prev,
          [msg.data!.task_id]: {
            progress: 100,
            message: '',
            status: msg.data!.status as 'completed' | 'failed',
          },
        }))
      }
    }, { token })
    return () => sub.close()
  }, [token])

  return tasks
}
