// Auto-generated audit-system API client
import type { Entity, QAResult, DashboardData, InferenceResult, InferenceRequest } from './types';

export class AuditClient {
  private baseUrl: string;
  private token: string | null = null;

  constructor(baseUrl: string = '/api/v1') {
    this.baseUrl = baseUrl;
  }

  setToken(token: string) {
    this.token = token;
  }

  private async request<T>(method: string, path: string, body?: any): Promise<T> {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`;
    const res = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  // ─── 知识图谱 ───
  async getEntity(id: string): Promise<Entity> {
    return this.request('GET', `/graph/entities/${id}`);
  }

  async listEntities(type?: string, limit = 50): Promise<{ items: Entity[]; total: number }> {
    const q = new URLSearchParams();
    if (type) q.set('type', type);
    q.set('limit', String(limit));
    return this.request('GET', `/graph/entities?${q}`);
  }

  async getRelated(id: string, topK = 10): Promise<{ items: Array<{ entity: Entity; score: number }> }> {
    return this.request('GET', `/graph/entities/${id}/related?top_k=${topK}`);
  }

  async askQuestion(question: string): Promise<QAResult> {
    return this.request('POST', '/graph/qa', { question });
  }

  // ─── 仪表盘 ───
  async getDashboard(): Promise<DashboardData> {
    return this.request('GET', '/aggregate/dashboard');
  }

  // ─── AI 推理 ───
  async infer(req: InferenceRequest): Promise<InferenceResult> {
    // 实际端点可能不同,此处为示例
    return this.request('POST', '/ai/chat', req);
  }

  // ─── SSE ───
  subscribeSSE(channel: string = 'default', onMessage: (data: any) => void): () => void {
    const es = new EventSource(`${this.baseUrl}/realtime/sse/${channel}`);
    es.onmessage = (e) => {
      try { onMessage(JSON.parse(e.data)); } catch { onMessage(e.data); }
    };
    return () => es.close();
  }

  // ─── WebSocket ───
  connectWS(onMessage: (msg: any) => void): WebSocket {
    const wsUrl = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${this.baseUrl}/realtime/ws`;
    const ws = new WebSocket(wsUrl);
    ws.onmessage = (e) => {
      try { onMessage(JSON.parse(e.data)); } catch { onMessage(e.data); }
    };
    return ws;
  }
}

export const audit = new AuditClient();
