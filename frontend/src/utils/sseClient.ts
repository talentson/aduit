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