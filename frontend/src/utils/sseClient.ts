type SSECallbacks<T> = {
  onChunk?: (text: string) => void
  onResult?: (result: T) => void
  onError?: (message: string) => void
  onProgress?: (stage: string, pct?: number) => void
  onDone?: () => void
}

export const sseClient = {
  async stream<T = unknown>(
    req: { url: string; body: unknown },
    callbacks: SSECallbacks<T>,
  ): Promise<T | null> {
    const rawData = localStorage.getItem('audit-v6-auth')
    let token: string | null = null
    if (rawData) {
      try {
        const parsed = JSON.parse(rawData)
        token = parsed?.state?.token ?? null
      } catch {
        token = null
      }
    }
    const baseURL = import.meta.env?.VITE_API_BASE_URL || '/api/v1'

    const response = await fetch(`${baseURL}${req.url}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(req.body),
    })

    if (!response.ok) {
      let errText = `请求失败(${response.status})`
      try {
        const errJson = await response.json()
        errText = errJson?.message || errJson?.detail || errText
      } catch { /* ignore */ }
      callbacks.onError?.(errText)
      throw new Error(errText)
    }

    const reader = response.body?.getReader()
    if (!reader) throw new Error('No response body')

    const decoder = new TextDecoder()
    let buffer = ''
    let finalResult: T | null = null

    // eslint-disable-next-line no-constant-condition
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        const data = line.slice(6)
        if (data === '[DONE]') {
          callbacks.onDone?.()
          continue
        }
        try {
          const parsed = JSON.parse(data)
          const eventType = parsed.type || (parsed.content ? 'chunk' : 'unknown')
          switch (eventType) {
            case 'chunk':
            case 'token':
              if (parsed.content) callbacks.onChunk?.(parsed.content)
              break
            case 'result':
              finalResult = (parsed.data ?? parsed) as T
              callbacks.onResult?.(finalResult)
              break
            case 'error':
              callbacks.onError?.(parsed.message || '处理失败')
              break
            case 'progress':
              callbacks.onProgress?.(parsed.stage || '', parsed.pct)
              break
            default:
              if (parsed.content && !parsed.type) {
                callbacks.onChunk?.(parsed.content)
              }
          }
        } catch {
          callbacks.onChunk?.(data)
        }
      }
    }

    callbacks.onDone?.()
    return finalResult
  },
}

export enum SseEventType {
  TOKEN = 'token',
  CHUNK = 'chunk',
  PROGRESS = 'progress',
  FINDING = 'finding',
  METRIC = 'metric',
  ISSUE = 'issue',
  RESULT = 'result',
  DONE = 'done',
  ERROR = 'error',
  HEARTBEAT = 'heartbeat',
}

export interface ParsedSseEvent<T = unknown> {
  type: SseEventType
  id?: string
  payload: T
}

export function parseSseEvent(raw: string): ParsedSseEvent<Record<string, unknown>> {
  const lines = raw.split('\n')
  let type: SseEventType | undefined
  let id: string | undefined
  const dataLines: string[] = []
  for (const line of lines) {
    if (line.startsWith('event: ')) type = line.slice(7).trim() as SseEventType
    else if (line.startsWith('id: ')) id = line.slice(4).trim()
    else if (line.startsWith('data: ')) dataLines.push(line.slice(6))
  }
  const payloadStr = dataLines.join('\n')
  let payload: Record<string, unknown> = {}
  if (payloadStr) {
    try {
      payload = JSON.parse(payloadStr)
    } catch {
      // 畸形 data 载荷: 返回空 payload, 避免中断调用方解析流程
      payload = {}
    }
  }
  return { type: type!, id, payload }
}
