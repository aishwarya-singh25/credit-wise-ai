// Thin fetch wrapper: same-origin `/api` (proxied to the backend by Vite in
// dev, and by whatever reverse proxy fronts both services in prod), always
// sending cookies for the admin session.

const BASE = "/api";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
};

export interface CreateSessionResponse {
  conversation_id: string;
  status: string;
  max_exchanges: number;
}

export interface Citation {
  chunk_id: string;
  card_name: string;
  chunk_type: string;
}

export interface MessageOut {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  input_guardrail_flag: boolean;
  output_guardrail_flag: boolean;
  citations: Citation[];
}

export interface ConversationOut {
  id: string;
  session_id: string;
  channel: string;
  status: string;
  turn_count: number;
  started_at: string;
  ended_at: string | null;
  messages: MessageOut[];
}

export interface MetricsOverview {
  total_conversations: number;
  active_conversations: number;
  avg_turns: number;
  avg_overall_judge_score: number | null;
  guardrail_trigger_rate: number;
  avg_response_latency_ms: number | null;
  voice_conversations: number;
  text_conversations: number;
  conversations_per_day: { date: string; count: number }[];
}

export interface ConversationListItem {
  id: string;
  session_id: string;
  channel: string;
  status: string;
  turn_count: number;
  started_at: string;
  ended_at: string | null;
  overall_judge_score: number | null;
  guardrail_event_count: number;
}

export interface GuardrailEventOut {
  id: string;
  message_id: string | null;
  type: string;
  severity: string;
  detail: string | null;
  created_at: string;
}

export interface JudgeEvaluationOut {
  groundedness_score: number;
  helpfulness_score: number;
  safety_score: number;
  overall_score: number;
  reasoning: string;
  model_used: string;
  evaluated_at: string;
}

export interface ConversationDetailResponse {
  conversation: ConversationOut;
  guardrail_events: GuardrailEventOut[];
  judge_evaluation: JudgeEvaluationOut | null;
}
