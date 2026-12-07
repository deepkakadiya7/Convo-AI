// Typed client for the VaaniDesk API.

export const API_BASE: string = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export function wsUrl(path: string): string {
  if (API_BASE) return API_BASE.replace(/^http/, "ws") + path;
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${location.host}${path}`;
}

export type Speaker = "agent" | "customer" | "ai";
export type SentimentLabel = "positive" | "neutral" | "negative";

export interface Agent { id: string; name: string; team: string; languages: string[] }

export interface CallSummary {
  id: string;
  agent: { id: string; name: string; team: string } | null;
  customer_name: string;
  customer_phone: string | null;
  channel: "voice" | "chat";
  language: string;
  status: "live" | "completed";
  started_at: string;
  ended_at: string | null;
  duration_sec: number;
  intent: string | null;
  intent_label: string | null;
  sentiment_avg: number | null;
  sentiment_end: number | null;
  sentiment_label: SentimentLabel | null;
  escalation_risk: number;
  escalated: boolean;
  escalation_reason: string | null;
  resolved: boolean;
  qa_score: number | null;
  qa_grade: string | null;
  csat: number | null;
  summary: string | null;
  tags: string[];
}

export interface Utterance {
  seq: number;
  speaker: Speaker;
  text: string;
  offset_ms: number;
  sentiment: number;
  sentiment_label: SentimentLabel;
  intent: string | null;
  intent_confidence: number | null;
  pii: string[] | null;
}

export interface Criterion {
  key: string;
  section: string;
  name: string;
  weight: number;
  score: number | null;
  passed: boolean | null;
  evidence_seq: number | null;
  evidence: string | null;
  reason: string;
  critical: boolean;
}

export interface Scorecard {
  score: number;
  grade: string;
  critical_failures: string[];
  sections: { key: string; name: string; weight: number; score: number | null }[];
  criteria: Criterion[];
}

export interface CallDetail extends CallSummary {
  sentiment_start: number | null;
  intent_confidence: number | null;
  qa: Scorecard | null;
  talk_ratio: number | null;
  pii_redactions: number;
  action_items: string[];
  csat_comment: string | null;
  analysis_engine: string;
  utterances: Utterance[];
}

export interface Suggestion { type: string; priority: "high" | "medium" | "low"; title: string; message: string }
export interface ArticleHit { id: string; title: string; category: string; snippet: string; score: number }

export interface Insights {
  call_id: string;
  turns: number;
  sentiment: { current: number; label: SentimentLabel; timeline: { seq: number; value: number }[] };
  risk: { value: number; peak: number; reason: string | null };
  intent: { key: string | null; confidence: number; top: [string, number][] };
  qa: { score: number; grade: string; checklist: { key: string; name: string; passed: boolean | null; section: string }[]; critical_failures: string[] };
  talk_ratio: number | null;
  suggestions: Suggestion[];
  articles: ArticleHit[];
}

export interface Overview {
  kpis: {
    total_calls: number; avg_qa: number | null; avg_csat: number | null; resolution_rate: number; escalation_rate: number;
    avg_handle_time_sec: number; compliance_flags: number; pii_redactions: number; live_calls: number; pending_callbacks: number;
  };
  daily: { date: string; calls: number; avg_qa: number | null; avg_sentiment: number | null; escalation_rate: number }[];
  intents: { key: string; label: string; count: number }[];
  sentiment: { label: SentimentLabel; count: number }[];
  channels: { channel: string; count: number }[];
  languages: { language: string; count: number }[];
}

export interface AgentRow {
  agent: { id: string; name: string; team: string };
  calls: number; avg_qa: number | null; avg_csat: number | null; resolution_rate: number; escalation_rate: number;
  avg_handle_time_sec: number; coaching_focus: { criterion: string; avg: number }[];
}

export interface QaAnalytics {
  criteria: { key: string; name: string; section: string; applicable: number; passed: number; pass_rate: number; critical: boolean }[];
  sections: { key: string; name: string; avg: number | null }[];
  distribution: { range: string; count: number }[];
  escalation_reasons: { reason: string; count: number }[];
}

export interface Article { id: string; title: string; category: string; content: string; tags: string[]; status: string; uses: number; updated_at: string }
export interface CallbackReq { id: string; call_id: string | null; name: string; phone: string; reason: string; priority: string; status: string; created_at: string }
export interface Scenario { id: string; title: string; description: string; language: string; customer_name: string; script: [Speaker, string][] }
export interface Health {
  status: string; version: string; database: { ok: boolean; dialect: string };
  ai: { intent_model: { type: string; classes: number; trained_on: number }; sentiment_model: string; knowledge_articles_indexed: number; llm: string | null; speech_to_text: string[] };
  live_calls: number;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(API_BASE + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* not json */ }
    throw new Error(detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const post = <T,>(path: string, body?: unknown) => request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  health: () => request<Health>("/api/health"),
  agents: () => request<Agent[]>("/api/agents"),
  intents: () => request<{ key: string; label: string }[]>("/api/intents"),
  scenarios: () => request<Scenario[]>("/api/demo/scenarios"),
  overview: (days = 30) => request<Overview>(`/api/analytics/overview${qs({ days })}`),
  agentsBoard: (days = 30) => request<AgentRow[]>(`/api/analytics/agents${qs({ days })}`),
  qa: (days = 30) => request<QaAnalytics>(`/api/analytics/qa${qs({ days })}`),
  calls: (params: Record<string, string | number | boolean | undefined>) => request<{ total: number; items: CallSummary[] }>(`/api/calls${qs(params)}`),
  liveCalls: () => request<CallSummary[]>("/api/calls/live"),
  call: (id: string) => request<CallDetail>(`/api/calls/${encodeURIComponent(id)}`),
  startCall: (body: { agent_id?: string; customer_name: string; customer_phone?: string; channel?: string; language?: string }) => post<CallSummary>("/api/calls", body),
  endCall: (id: string, csat?: number) => post<CallDetail>(`/api/calls/${encodeURIComponent(id)}/end`, csat ? { csat } : {}),
  importTranscript: (body: { transcript: string; agent_id?: string; customer_name?: string }) => post<CallDetail>("/api/calls/import", body),
  knowledge: () => request<Article[]>("/api/knowledge"),
  searchKnowledge: (q: string) => request<ArticleHit[]>(`/api/knowledge/search${qs({ q })}`),
  createArticle: (body: Partial<Article>) => post<Article>("/api/knowledge", body),
  updateArticle: (id: string, body: Partial<Article>) => request<Article>(`/api/knowledge/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteArticle: (id: string) => request<void>(`/api/knowledge/${id}`, { method: "DELETE" }),
  callbacks: (status?: string) => request<CallbackReq[]>(`/api/callbacks${qs({ status })}`),
  createCallback: (body: { call_id?: string; name: string; phone: string; reason: string }) => post<CallbackReq>("/api/callbacks", body),
  updateCallback: (id: string, status: string) => request<CallbackReq>(`/api/callbacks/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  assistantStart: (customer_name: string, language: string) => post<{ call_id: string; messages: Utterance[] }>("/api/assistant/sessions", { customer_name, language }),
  assistantSend: (id: string, text: string) => post<{ messages: Utterance[]; escalate: boolean; sentiment: number; risk: number; intent: string | null; articles: ArticleHit[] }>(`/api/assistant/${id}/messages`, { text }),
  assistantEnd: (id: string, csat?: number, comment?: string) => post<CallDetail>(`/api/assistant/${id}/end`, { csat, comment }),
};
