import api from './client'

export const aiAPI = {
  chat: (query: string, context?: Record<string, any>) =>
    api.post('/ai/chat', null, { params: { query, context } }),
  analyzeData: (data: Record<string, any>) => api.post('/ai/analyze', data),
  generateContent: (prompt: string, context?: Record<string, any>) =>
    api.post('/ai/generate', null, { params: { prompt, context } }),
}
