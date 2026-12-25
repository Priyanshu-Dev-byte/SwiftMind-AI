export type LLMProviderChoice = "default" | "gemini" | "anthropic" | "ollama";

export interface Citation {
  index: number;
  title: string;
  section: string;
  doc_type: string;
  source_url: string;
  score: number;
  snippet: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  citations?: Citation[];
  provider?: string;
  model?: string;
  retrieval_ms?: number;
  generation_ms?: number;
  total_ms?: number;
  error?: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface DependencyStatus {
  ok: boolean;
  detail: string;
}

export interface ReadyResponse {
  status: "ready" | "not_ready";
  qdrant: DependencyStatus;
  ollama: DependencyStatus;
  collection_points: number | null;
  llm_provider: string;
  llm_model: string;
  llm_configured: boolean;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  provider: string;
  model: string;
  retrieval_ms: number;
  generation_ms: number;
  total_ms: number;
}
