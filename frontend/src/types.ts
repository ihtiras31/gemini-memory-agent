export interface HealthStatus {
  status: string;
  mode: 'live' | 'demo';
  chat_model: string;
  embed_model: string;
  last_error: string | null;
  active_memories: number;
  sessions_count: number;
}

export interface Session {
  id: string;
  title: string;
  summary: string;
  created_at: number;
  updated_at: number;
  message_count?: number;
}

export interface ScoringWeights {
  alpha: number;
  beta: number;
  gamma: number;
  decay_lambda: number;
}

export interface RecalledMemory {
  id: string;
  content: string;
  category: string;
  importance: number;
  entities: string[];
  source_session_id: string | null;
  source_session_title: string;
  is_cross_session: boolean;
  age_days: number;
  semantic_score: number;
  decay_score: number;
  graph_boost: number;
  total_score: number;
  created_at: number;
  updated_at: number;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: 'user' | 'assistant';
  content: string;
  recalled: RecalledMemory[];
  created_at: number;
  events?: MemoryEvent[];
}

export interface MemoryRecord {
  id: string;
  content: string;
  category: string;
  importance: number;
  source_session_id: string | null;
  source_session_title?: string | null;
  entities: string[];
  status: 'active' | 'superseded';
  superseded_by: string | null;
  created_at: number;
  updated_at: number;
  last_accessed_at: number;
}

export interface MemoryEvent {
  id: string;
  action: 'ADD' | 'UPDATE' | 'CONFLICT_RESOLVED' | 'DELETE' | string;
  memory_id: string | null;
  detail: string;
  session_id: string | null;
  created_at: number;
}

export interface GraphNode {
  id: string;
  label: string;
  type: 'user' | 'entity' | 'memory' | 'session';
  degree: number;
  full_content?: string;
  category?: string;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
  weight: number;
}

export interface GraphPayload {
  nodes: GraphNode[];
  edges: GraphEdge[];
}
