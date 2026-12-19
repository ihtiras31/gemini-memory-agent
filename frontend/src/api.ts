import type {
  ChatMessage,
  GraphPayload,
  HealthStatus,
  MemoryEvent,
  MemoryRecord,
  RecalledMemory,
  ScoringWeights,
  Session,
} from './types';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<HealthStatus>('/api/health'),

  saveApiKey: (api_key: string, persist = true) =>
    request<{ mode: 'live' | 'demo'; has_key: boolean }>('/api/settings/api-key', {
      method: 'POST',
      body: JSON.stringify({ api_key, persist }),
    }),

  listSessions: () => request<Session[]>('/api/sessions'),

  createSession: (title = 'Yeni Sohbet') =>
    request<Session>('/api/sessions', {
      method: 'POST',
      body: JSON.stringify({ title }),
    }),

  deleteSession: (sessionId: string) =>
    request<{ deleted: boolean }>(`/api/sessions/${sessionId}`, { method: 'DELETE' }),

  getSessionMessages: (sessionId: string) =>
    request<{ session: Session; messages: ChatMessage[] }>(`/api/sessions/${sessionId}/messages`),

  sendMessage: (sessionId: string, message: string, weights: ScoringWeights) =>
    request<{
      session: Session;
      user_message: ChatMessage;
      assistant_message: ChatMessage;
      recalled: RecalledMemory[];
      events: MemoryEvent[];
      mode: 'live' | 'demo';
    }>(`/api/sessions/${sessionId}/chat`, {
      method: 'POST',
      body: JSON.stringify({ message, top_k: 5, weights }),
    }),

  listMemories: (status = 'all') => request<MemoryRecord[]>(`/api/memories?status=${status}`),

  searchMemories: (query: string, weights: ScoringWeights, sessionId?: string) =>
    request<{ query: string; results: RecalledMemory[] }>('/api/memories/search', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: 8, session_id: sessionId, weights }),
    }),

  deleteMemory: (memoryId: string) =>
    request<{ deleted: boolean }>(`/api/memories/${memoryId}`, { method: 'DELETE' }),

  getGraph: () => request<GraphPayload>('/api/graph'),

  getEvents: () => request<MemoryEvent[]>('/api/events?limit=80'),

  syncAntigravity: () =>
    request<{
      conversations_scanned: number;
      conversations_indexed: number;
      memories_added: number;
      skipped_unchanged: number;
    }>('/api/sync/antigravity', { method: 'POST' }),
};
