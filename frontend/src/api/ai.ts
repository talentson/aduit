import api from './client'
import { sseClient } from '../utils/sseClient'
import type { AnalysisRequest, AnalysisResponse, AIChatRequest, AIChatResponse } from '../types'

/** AI 分析 API — 对应后端 /analysis 路由 */
export const analysisAPI = {
  /** 分析文档 — 对应 POST /analysis/analyze */
  analyze: (data: AnalysisRequest) =>
    api.post<AnalysisResponse>('/analysis/analyze', data),

  /** 流式分析 — 对应 POST /analysis/stream (SSE) */
  analyzeStream: async (
    data: AnalysisRequest,
    onChunk: (text: string) => void,
    onDone: (result: AnalysisResponse) => void,
    onError: (err: Error) => void,
  ) => {
    try {
      await sseClient.stream<AnalysisResponse>(
        { url: '/analysis/stream', body: data },
        {
          onChunk,
          onResult: onDone,
          onError: (msg) => onError(new Error(msg)),
        },
      )
    } catch (err) {
      onError(err as Error)
    }
  },

  /** AI 对话 — 对应 POST /analysis/chat */
  chat: (data: { message: string; system_prompt?: string; temperature?: number; context?: string[] }, opts?: { signal?: AbortSignal }) =>
    api.post<{ role: string; content: string }>('/analysis/chat', {
      message: data.message,
      context: data.context,
      temperature: data.temperature ?? 0.1,
    }, opts),

  /** AI 流式对话 — 对应 POST /analysis/chat/stream (SSE) */
  chatStream: async (
    data: { message: string; system_prompt?: string; temperature?: number; context?: string[] },
    onChunk: (text: string) => void,
    onDone: () => void,
    onError: (err: Error) => void,
  ) => {
    try {
      await sseClient.stream<void>(
        { url: '/analysis/chat/stream', body: data },
        {
          onChunk,
          onDone,
          onError: (msg) => onError(new Error(msg)),
        },
      )
    } catch (err) {
      onError(err as Error)
    }
  },

  /** 取证分析 — 对应 POST /analysis/forensics */
  forensics: (data: { document_text: string; evidence_issues?: string[]; project_context?: string }, opts?: { signal?: AbortSignal }) =>
    api.post('/analysis/forensics', data, opts),

  /** AI 工作台 — 对应 POST /analysis/workbench */
  workbench: (data: { document_text: string; project_id?: string; auto_create_evidence?: boolean; knowledge_top_k?: number }, opts?: { signal?: AbortSignal }) =>
    api.post('/analysis/workbench', data, opts),
}

/** AI API（兼容旧调用）— 内部转发到 /analysis 路由。
 *  注：AI 对话历史目前后端未提供查询端点（仅 POST /analysis/chat/messages 多轮对话，无 GET 历史检索），
 *  故不再保留恒返回空数组的 getHistory 死桩；如需历史能力，请在后端新增 GET /analysis/chat/history 后在此接入。 */
export const aiAPI = {
  /** 对话 — 对应 POST /analysis/chat */
  chat: (data: AIChatRequest, opts?: { signal?: AbortSignal }) =>
    api.post<AIChatResponse>('/analysis/chat', {
      message: data.message,
      context: data.context,
      temperature: 0.1,
    }, opts),
}