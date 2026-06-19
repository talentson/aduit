type SSECallback<T> = {
  onChunk: (text: string) => void
  onResult: (result: T) => void
}

export const sseClient = {
  async stream<T>(
    req: { url: string; body: unknown },
    callbacks: SSECallback<T>,
  ): Promise<void> {
    const token = localStorage.getItem('auth-token')
    const baseURL = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1'
    
    const response = await fetch(`${baseURL}${req.url}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(req.body),
    })
    
    if (!response.ok) throw new Error(`SSE request failed: ${response.status}`)
    
    const reader = response.body?.getReader()
    if (!reader) throw new Error('No response body')
    
    const decoder = new TextDecoder()
    let buffer = ''
    
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6)
          if (data === '[DONE]') continue
          try {
            const parsed = JSON.parse(data)
            if (parsed.content) callbacks.onChunk(parsed.content)
          } catch {
            callbacks.onChunk(data)
          }
        }
      }
    }
  },
}

// SSE 事件类型与解析（QW-4.3），与 docs/SSE_PROTOCOL.md / app/core/sse_events.py 同步。
export enum SseEventType {
  TOKEN = 'token',
  PROGRESS = 'progress',
  FINDING = 'finding',
  METRIC = 'metric',
  ISSUE = 'issue',
  DONE = 'done',
  ERROR = 'error',
  HEARTBEAT = 'heartbeat',
}

export interface ParsedSseEvent<T = any> {
  type: SseEventType
  id?: string
  payload: T
}

export function parseSseEvent(raw: string): ParsedSseEvent {
  const lines = raw.split('\n')
  let type: SseEventType | undefined
  let id: string | undefined
  const dataLines: string[] = []
  for (const line of lines) {
    if (line.startsWith('event: ')) type = line.slice(7).trim() as SseEventType
    else if (line.startsWith('id: ')) id = line.slice(4).trim()
    else if (line.startsWith('data: ')) dataLines.push(line.slice(6))
  }
  const payload = dataLines.length ? JSON.parse(dataLines.join('\n')) : {}
  return { type: type!, id, payload }
}