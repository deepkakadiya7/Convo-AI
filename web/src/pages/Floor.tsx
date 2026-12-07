import clsx from "clsx";
import { AlertTriangle, Ear, MessageSquareQuote, PhoneIncoming, Send, Users } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Avatar, STATUS_META } from "../components/Layout";
import { Badge, Button, Card, Empty, PageHeader, QaScore, RiskBar, SentimentBadge, inputClass } from "../components/ui";
import { api, type Agent, type CallSummary, type Insights, type Utterance } from "../lib/api";
import { useEvent, useEvents } from "../lib/events";
import { fmtDate, fmtDuration } from "../lib/format";
import { useAsync, useSocket } from "../lib/hooks";

interface LiveRow { call: CallSummary; last?: Utterance; risk?: number; sentiment?: number }
interface Alert { title: string; message: string; at: string; call_id: string }

export default function Floor() {
  const { status } = useEvents();
  const [rows, setRows] = useState<Record<string, LiveRow>>({});
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [focus, setFocus] = useState<string | null>(null);
  const agents = useAsync(() => api.agents(), []);
  const callbacks = useAsync(() => api.callbacks("pending"), []);
  const [, tick] = useState(0);

  useAsync(async () => {
    const live = await api.liveCalls();
    setRows(Object.fromEntries(live.map((c) => [c.id, { call: c, risk: c.escalation_risk }])));
    return live;
  }, []);
  useEffect(() => {
    const t = setInterval(() => tick((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, []);

  useEvent((msg) => {
    if (msg.type === "call_started") setRows((r) => ({ ...r, [msg.call.id]: { call: msg.call } }));
    if (msg.type === "call_update") setRows((r) => ({ ...r, [msg.call.id]: { call: msg.call, last: msg.last_utterance, risk: msg.risk.value, sentiment: msg.sentiment } }));
    if (msg.type === "call_ended") setRows((r) => { const n = { ...r }; delete n[msg.call.id]; return n; });
    if (msg.type === "alert") setAlerts((a) => [msg as Alert, ...a].slice(0, 20));
    if (msg.type === "agent_status") agents.setData((list) => (list ?? []).map((a) => (a.id === msg.user.id ? { ...a, status: msg.user.status } : a)));
    if (msg.type === "callback_created") callbacks.setData((c) => [msg.callback, ...(c ?? [])]);
    if (msg.type === "callback_updated") callbacks.setData((c) => (c ?? []).filter((x) => x.id !== msg.callback.id || msg.callback.status === "pending"));
  });

  const live = Object.values(rows).sort((a, b) => (b.risk ?? 0) - (a.risk ?? 0));
  const team = useMemo(() => (agents.data ?? []).filter((a) => a.role === "agent"), [agents.data]);
  const counts = team.reduce<Record<string, number>>((m, a) => ({ ...m, [a.status]: (m[a.status] ?? 0) + 1 }), {});
  const callByAgent = Object.fromEntries(live.filter((r) => r.call.agent).map((r) => [r.call.agent!.id, r]));

  return (
    <div>
      <PageHeader
        title="Live floor"
        subtitle="Every active call and agent in real time. Calls are sorted by escalation risk; click one to listen in and whisper to the agent."
        actions={<Badge tone={status === "open" ? "green" : "amber"}><span className={clsx("h-1.5 w-1.5 rounded-full", status === "open" ? "live-dot bg-emerald-500" : "bg-amber-500")} />{status === "open" ? "real-time connected" : "reconnecting"}</Badge>}
      />

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Live calls" value={live.length} tone="text-rose-600" />
        {(["available", "on_call", "wrap_up", "break"] as const).map((s) => (
          <Stat key={s} label={STATUS_META[s].label} value={counts[s] ?? 0} dot={STATUS_META[s].dot} />
        ))}
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {live.length === 0 ? (
            <Card><Empty>No active calls right now. Open the <Link to="/console" className="mx-1 font-medium text-brand-600">agent console</Link> or the <a className="mx-1 font-medium text-brand-600" href="/support/vaanitel" target="_blank" rel="noreferrer">customer support page</a> in another tab and calls appear here instantly.</Empty></Card>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {live.map(({ call, last, risk, sentiment }) => (
                <button key={call.id} onClick={() => setFocus(call.id)} className={clsx("fade-in rounded-xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md", focus === call.id ? "border-brand-400 ring-2 ring-brand-100" : (risk ?? 0) >= 70 ? "border-rose-300 bg-rose-50/30" : "border-slate-200")}>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm font-semibold"><span className="live-dot h-2 w-2 rounded-full bg-rose-500" /> {call.customer_name}</span>
                    <span className="flex items-center gap-2 text-xs tabular-nums text-slate-500">{fmtDuration((Date.now() - new Date(call.started_at).getTime()) / 1000)}<Badge tone={call.channel === "chat" ? "sky" : "slate"}>{call.source === "widget" ? "bot" : call.channel}</Badge></span>
                  </div>
                  <div className="mt-1 text-xs text-slate-500">{call.agent?.name ?? "Virtual assistant"} · {call.language} · {call.intent_label ?? "detecting intent"}</div>
                  <div className="mt-3 grid grid-cols-3 items-center gap-2 text-xs">
                    <div className="col-span-2"><span className="text-slate-500">Risk</span><RiskBar value={risk ?? call.escalation_risk} /></div>
                    <div className="text-right"><span className="block text-slate-500">QA</span><QaScore score={call.qa_score} /></div>
                  </div>
                  <div className="mt-2"><SentimentBadge label={call.sentiment_label} value={sentiment ?? call.sentiment_end} /></div>
                  {last && <p className="mt-2 line-clamp-2 text-xs text-slate-600"><b className="uppercase">{last.speaker}:</b> {last.text}</p>}
                </button>
              ))}
            </div>
          )}
          {focus && rows[focus] && <ListenIn callId={focus} agent={rows[focus]!.call.agent?.name} onClose={() => setFocus(null)} />}

          <Card title={<span className="flex items-center gap-2"><Users className="h-4 w-4" /> Agents</span>}>
            {team.length === 0 ? <Empty>No agents yet. Invite them from the Team page.</Empty> : (
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {team.map((a: Agent) => {
                  const row = callByAgent[a.id];
                  return (
                    <div key={a.id} className="flex items-center gap-3 rounded-lg border border-slate-100 p-2">
                      <div className="relative"><Avatar name={a.name} /><span className={clsx("absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full ring-2 ring-white", STATUS_META[a.status].dot)} /></div>
                      <div className="min-w-0 text-xs">
                        <div className="truncate font-medium text-slate-800">{a.name}</div>
                        <div className="truncate text-slate-500">{row ? <button className="text-brand-600" onClick={() => setFocus(row.call.id)}>with {row.call.customer_name}</button> : `${STATUS_META[a.status].label} · ${a.team}`}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card title={<span className="flex items-center gap-2"><AlertTriangle className="h-4 w-4 text-rose-500" /> Escalation alerts</span>}>
            {alerts.length === 0 ? <Empty>Alerts fire when a live call crosses your escalation threshold.</Empty> : (
              <ul className="space-y-2">
                {alerts.map((a, i) => (
                  <li key={i}><button onClick={() => setFocus(a.call_id)} className="fade-in w-full rounded-lg bg-rose-50 p-2 text-left text-xs text-rose-800 hover:bg-rose-100">
                    <div className="font-semibold">{a.title}</div><div>{a.message}</div><div className="mt-1 text-[10px] text-rose-500">{fmtDate(a.at)}</div>
                  </button></li>
                ))}
              </ul>
            )}
          </Card>
          <Card title={<span className="flex items-center gap-2"><PhoneIncoming className="h-4 w-4 text-brand-600" /> Pending callbacks ({callbacks.data?.length ?? 0})</span>} action={<Link to="/callbacks" className="text-xs font-medium text-brand-600">Manage</Link>}>
            {!callbacks.data?.length ? <Empty>No pending callbacks.</Empty> : (
              <ul className="space-y-2">
                {callbacks.data.slice(0, 6).map((c) => (
                  <li key={c.id} className="rounded-lg border border-slate-200 p-2 text-xs">
                    <div className="flex items-center justify-between"><span className="font-semibold text-slate-800">{c.name}</span>{c.priority === "high" ? <Badge tone="rose">high</Badge> : <Badge>normal</Badge>}</div>
                    <p className="mt-1 line-clamp-2 text-slate-600">{c.reason || "No reason given"}</p>
                    <div className="mt-1 text-slate-400">{c.assignee ? `→ ${c.assignee}` : "unassigned"} · {fmtDate(c.created_at)}</div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value, dot, tone }: { label: string; value: number; dot?: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
      <div className="flex items-center gap-2 text-xs text-slate-500">{dot && <span className={clsx("h-2 w-2 rounded-full", dot)} />}{label}</div>
      <div className={clsx("mt-1 text-2xl font-semibold tabular-nums text-slate-900", tone)}>{value}</div>
    </div>
  );
}

function ListenIn({ callId, agent, onClose }: { callId: string; agent?: string; onClose: () => void }) {
  const [utterances, setUtterances] = useState<Utterance[]>([]);
  const [insights, setInsights] = useState<Insights | null>(null);
  const [sent, setSent] = useState<string[]>([]);
  const [text, setText] = useState("");
  const sock = useSocket(`/ws/calls/${callId}`, (msg) => {
    if (msg.type === "snapshot") setUtterances(msg.call.utterances);
    if (msg.type === "utterance") setUtterances((u) => (u.some((x) => x.seq === msg.utterance.seq) ? u : [...u, msg.utterance]));
    if (msg.type === "insights") setInsights(msg.insights);
  });
  const whisper = (t: string) => {
    if (!t.trim()) return;
    if (sock.send({ type: "coach", text: t.trim() })) { setSent((s) => [...s, t.trim()]); setText(""); }
  };
  const quick = ["Acknowledge their frustration first", "Offer a goodwill credit", "Confirm the timeline in writing", "Transfer to Tier 2", "Avoid promising dates we can't meet"];
  return (
    <Card title={<span className="flex items-center gap-2"><Ear className="h-4 w-4" /> Listening in {agent && <span className="font-normal text-slate-400">· {agent}</span>}</span>} action={<Button variant="ghost" onClick={onClose}>Close</Button>}>
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="max-h-80 space-y-2 overflow-y-auto lg:col-span-3">
          {utterances.map((u) => (
            <p key={u.seq} className="fade-in text-sm"><b className={clsx("text-xs uppercase", u.speaker === "customer" ? "text-slate-700" : "text-brand-600")}>{u.speaker}</b> {u.text}</p>
          ))}
        </div>
        <div className="space-y-3 lg:col-span-2">
          {insights && <div className="flex items-center gap-3 text-xs"><RiskBar value={insights.risk.value} /><QaScore score={insights.qa.score} grade={insights.qa.grade} /></div>}
          {insights?.suggestions[0] && <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-800"><b>AI is coaching:</b> {insights.suggestions[0].title}</p>}
          {agent ? (
            <div>
              <div className="mb-1 flex items-center gap-1 text-xs font-semibold text-slate-600"><MessageSquareQuote className="h-3.5 w-3.5" /> Whisper to agent (customer can't see)</div>
              <div className="mb-2 flex flex-wrap gap-1">{quick.map((q) => <button key={q} onClick={() => whisper(q)} className="rounded-full bg-slate-100 px-2 py-1 text-[11px] text-slate-600 hover:bg-indigo-100 hover:text-indigo-700">{q}</button>)}</div>
              <div className="flex gap-2"><input className={inputClass} value={text} maxLength={500} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && whisper(text)} placeholder="Type a note..." /><Button onClick={() => whisper(text)}><Send className="h-4 w-4" /></Button></div>
              {sent.length > 0 && <ul className="mt-2 space-y-1 text-[11px] text-indigo-700">{sent.map((s, i) => <li key={i}>✓ {s}</li>)}</ul>}
            </div>
          ) : <p className="text-xs text-slate-500">This is a self-service bot conversation. It turns into a callback if the customer asks for a human.</p>}
        </div>
      </div>
    </Card>
  );
}
