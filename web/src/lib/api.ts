// Typed client for the VaaniDesk API.

export const API_BASE: string = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

const TOKEN_KEY = "vd_token";
// Per-tab session (so an agent and a supervisor can be open side by side),
// falling back to the last sign-in for freshly opened tabs.
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY) ?? localStorage.getItem(TOKEN_KEY),
  set: (t: string) => { sessionStorage.setItem(TOKEN_KEY, t); localStorage.setItem(TOKEN_KEY, t); },
  clear: () => { sessionStorage.removeItem(TOKEN_KEY); localStorage.removeItem(TOKEN_KEY); },
};
// Pin this tab to the session it opened with, so signing in as someone else in another tab doesn't change it.
if (!sessionStorage.getItem(TOKEN_KEY) && localStorage.getItem(TOKEN_KEY)) sessionStorage.setItem(TOKEN_KEY, localStorage.getItem(TOKEN_KEY)!);

/** WebSocket URL for a path, authenticated with the current session token. */
export function wsUrl(path: string): string {
  const base = API_BASE ? API_BASE.replace(/^http/, "ws") : `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}`;
  const token = tokenStore.get();
  return base + path + (token ? `${path.includes("?") ? "&" : "?"}token=${encodeURIComponent(token)}` : "");
}

export type Role = "admin" | "supervisor" | "agent";
export type AgentStatus = "available" | "on_call" | "wrap_up" | "break" | "offline";
export interface User {
  id: string; name: string; email: string; role: Role; team: string; languages: string[];
  status: AgentStatus; active: boolean; is_seed: boolean; must_change_password: boolean; last_login_at: string | null; created_at: string;
}
export interface Org {
  id: string; name: string; slug: string; is_demo: boolean;
  settings: { escalation_threshold: number; assistant_name: string; assistant_greeting: string; dispositions: string[]; webhook_url: string; webhook_secret_set: boolean };
}
export interface Session { token: string; user: User; org: Org }
export interface ApiKeyRow { id: string; name: string; prefix: string; created_at: string; last_used_at: string | null; revoked: boolean }
export interface AuditRow { id: string; user: string | null; action: string; detail: string; at: string }

export type Speaker = "agent" | "customer" | "ai";
export type SentimentLabel = "positive" | "neutral" | "negative";

export interface Agent { id: string; name: string; team: string; role: Role; status: AgentStatus; languages: string[] }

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
  source: string;
  disposition: string | null;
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
  agent_notes: string | null;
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
    agents_by_status: Record<string, number>;
  };
  hourly: { hour: number; calls: number }[];
  dispositions: { disposition: string; count: number }[];
  daily: { date: string; calls: number; avg_qa: number | null; avg_sentiment: number | null; escalation_rate: number }[];
  intents: { key: string; label: string; count: number }[];
  sentiment: { label: SentimentLabel; count: number }[];
  channels: { channel: string; count: number }[];
  languages: { language: string; count: number }[];
}

export interface AgentRow {
  agent: { id: string; name: string; team: string; status: AgentStatus };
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
export interface CallbackReq { id: string; call_id: string | null; name: string; phone: string; reason: string; priority: string; status: string; created_at: string; assigned_to: string | null; assignee: string | null }
export interface Scenario { id: string; title: string; description: string; language: string; customer_name: string; script: [Speaker, string][] }
export interface Health { status: string; version: string; demo_mode: boolean; llm: boolean; transcription: string[]; live_calls: number }

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(API_BASE + path, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(tokenStore.get() ? { Authorization: `Bearer ${tokenStore.get()}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (res.status === 401 && !path.startsWith("/api/auth/login")) window.dispatchEvent(new Event("vd:unauthorized"));
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail
        : Array.isArray(body.detail) ? body.detail.map((d: { loc?: string[]; msg: string }) => `${d.loc?.slice(-1)[0] ?? ""}: ${d.msg}`).join("; ")
        : JSON.stringify(body.detail);
    } catch { /* not json */ }
    throw new ApiError(detail || `Request failed (${res.status})`, res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const patch = <T,>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
const post = <T,>(path: string, body?: unknown) => request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  // auth & session
  login: (email: string, password: string) => post<Session>("/api/auth/login", { email, password }),
  signup: (body: { company: string; name: string; email: string; password: string }) => post<Session>("/api/auth/signup", body),
  demo: (role: Role) => post<Session>("/api/auth/demo", { role }),
  me: () => request<{ user: User; org: Org }>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) => post<{ ok: boolean }>("/api/auth/password", { current_password, new_password }),
  setStatus: (status: AgentStatus) => post<User>("/api/auth/status", { status }),
  // admin
  users: () => request<User[]>("/api/users"),
  createUser: (body: { name: string; email: string; role: Role; team: string; languages: string[] }) => post<{ user: User; temporary_password: string }>("/api/users", body),
  updateUser: (id: string, body: Partial<Pick<User, "name" | "role" | "team" | "languages" | "active">>) => patch<User>(`/api/users/${id}`, body),
  resetPassword: (id: string) => post<{ temporary_password: string }>(`/api/users/${id}/reset-password`),
  apiKeys: () => request<ApiKeyRow[]>("/api/api-keys"),
  createApiKey: (name: string) => post<{ id: string; name: string; prefix: string; key: string }>("/api/api-keys", { name }),
  revokeApiKey: (id: string) => request<void>(`/api/api-keys/${id}`, { method: "DELETE" }),
  settings: () => request<Org>("/api/settings"),
  updateSettings: (body: Record<string, unknown>) => patch<Org>("/api/settings", body),
  audit: () => request<AuditRow[]>("/api/audit"),
  roles: () => request<{ roles: Role[]; permissions: Record<Role, string[]> }>("/api/roles"),
  // operations
  health: () => request<Health>("/api/health"),
  agents: () => request<Agent[]>("/api/agents"),
  intents: () => request<{ key: string; label: string }[]>("/api/intents"),
  scenarios: () => request<Scenario[]>("/api/demo/scenarios"),
  overview: (days = 30, agent_id?: string) => request<Overview>(`/api/analytics/overview${qs({ days, agent_id })}`),
  agentsBoard: (days = 30) => request<AgentRow[]>(`/api/analytics/agents${qs({ days })}`),
  qa: (days = 30) => request<QaAnalytics>(`/api/analytics/qa${qs({ days })}`),
  calls: (params: Record<string, string | number | boolean | undefined>) => request<{ total: number; items: CallSummary[] }>(`/api/calls${qs(params)}`),
  liveCalls: () => request<CallSummary[]>("/api/calls/live"),
  call: (id: string) => request<CallDetail>(`/api/calls/${encodeURIComponent(id)}`),
  startCall: (body: { customer_name: string; customer_phone?: string; channel?: string; language?: string }) => post<CallSummary>("/api/calls", body),
  endCall: (id: string, csat?: number) => post<CallDetail>(`/api/calls/${encodeURIComponent(id)}/end`, csat ? { csat } : {}),
  wrapUp: (id: string, body: { disposition: string; notes: string; follow_up: boolean }) => post<CallDetail>(`/api/calls/${encodeURIComponent(id)}/wrap-up`, body),
  coach: (id: string, text: string) => post<unknown>(`/api/calls/${encodeURIComponent(id)}/coach`, { text }),
  importTranscript: (body: { transcript: string; customer_name?: string }) => post<CallDetail>("/api/calls/import", body),
  transcribe: (file: Blob, language: string) => {
    const fd = new FormData();
    fd.append("file", file, "audio.webm");
    fd.append("language", language);
    return request<{ text: string; provider: string }>("/api/transcribe", { method: "POST", body: fd });
  },
  knowledge: () => request<Article[]>("/api/knowledge"),
  searchKnowledge: (q: string) => request<ArticleHit[]>(`/api/knowledge/search${qs({ q })}`),
  createArticle: (body: Partial<Article>) => post<Article>("/api/knowledge", body),
  updateArticle: (id: string, body: Partial<Article>) => patch<Article>(`/api/knowledge/${id}`, body),
  deleteArticle: (id: string) => request<void>(`/api/knowledge/${id}`, { method: "DELETE" }),
  callbacks: (status?: string) => request<CallbackReq[]>(`/api/callbacks${qs({ status })}`),
  createCallback: (body: { call_id?: string; name: string; phone: string; reason: string; assigned_to?: string }) => post<CallbackReq>("/api/callbacks", body),
  updateCallback: (id: string, body: { status?: string; assigned_to?: string }) => patch<CallbackReq>(`/api/callbacks/${id}`, body),
  // public support page
  publicOrg: (slug: string) => request<{ name: string; slug: string; assistant_name: string; is_demo: boolean }>(`/api/public/${encodeURIComponent(slug)}`),
  chatStart: (slug: string, customer_name: string, language: string) => post<{ call_id: string; messages: Utterance[] }>(`/api/public/${encodeURIComponent(slug)}/sessions`, { customer_name, language }),
  chatSend: (slug: string, id: string, text: string) => post<{ messages: Utterance[]; escalate: boolean; sentiment: number; risk: number; intent: string | null }>(`/api/public/${encodeURIComponent(slug)}/sessions/${id}/messages`, { text }),
  chatCallback: (slug: string, id: string, body: { name: string; phone: string; reason: string }) => post<{ ok: boolean; message: string }>(`/api/public/${encodeURIComponent(slug)}/sessions/${id}/callback`, body),
  chatEnd: (slug: string, id: string, csat?: number) => post<{ ok: boolean }>(`/api/public/${encodeURIComponent(slug)}/sessions/${id}/end`, { csat }),
};
