import clsx from "clsx";
import { AlertTriangle, Ear, PhoneCall, PhoneIncoming } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, Empty, PageHeader, QaScore, RiskBar, SentimentBadge } from "../components/ui";
import { api, type CallbackReq, type CallSummary, type Insights, type Utterance } from "../lib/api";
import { fmtDate } from "../lib/format";
import { useAsync, useSocket } from "../lib/hooks";

interface LiveRow { call: CallSummary; last?: Utterance; risk?: number; sentiment?: number }
interface Alert { title: string; message: string; at: string; call_id: string }

export default function Monitor() {
  const [rows, setRows] = useState<Record<string, LiveRow>>({});
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [focus, setFocus] = useState<string | null>(null);
  const callbacks = useAsync(() => api.callbacks(), []);

  useAsync(async () => {
    const live = await api.liveCalls();
    setRows(Object.fromEntries(live.map((c) => [c.id, { call: c, risk: c.escalation_risk }])));
    return live;
  }, []);

  const sup = useSocket("/ws/supervisor", (msg) => {
    if (msg.type === "call_started") setRows((r) => ({ ...r, [msg.call.id]: { call: msg.call } }));
    if (msg.type === "call_update")
      setRows((r) => ({ ...r, [msg.call.id]: { call: msg.call, last: msg.last_utterance, risk: msg.risk.value, sentiment: msg.sentiment } }));
    if (msg.type === "call_ended") {
      setRows((r) => {
        const next = { ...r };
        delete next[msg.call.id];
        return next;
      });
    }
    if (msg.type === "alert") setAlerts((a) => [msg as Alert, ...a].slice(0, 20));
    if (msg.type === "callback_created") callbacks.setData((c) => [msg.callback as CallbackReq, ...(c ?? [])]);
    if (msg.type === "callback_updated") callbacks.setData((c) => (c ?? []).map((x) => (x.id === msg.callback.id ? msg.callback : x)));
  });

  const live = Object.values(rows).sort((a, b) => (b.risk ?? 0) - (a.risk ?? 0));
  const pending = (callbacks.data ?? []).filter((c) => c.status !== "done");

  return (
    <div>
      <PageHeader
        title="Live floor monitor"
        subtitle="Every active call across the floor, sorted by escalation risk. Click a call to listen in on the live transcript."
        actions={<Badge tone={sup.status === "open" ? "green" : "amber"}>{sup.status === "open" ? "real-time feed connected" : sup.status}</Badge>}
      />
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          {live.length === 0 ? (
            <Card><Empty>No active calls right now. Start one from the Agent Console (or the customer self-service chat) in another tab and it appears here instantly.</Empty></Card>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {live.map(({ call, last, risk, sentiment }) => (
                <button key={call.id} onClick={() => setFocus(call.id)} className={clsx("fade-in rounded-xl border bg-white p-4 text-left shadow-sm transition hover:shadow", focus === call.id ? "border-brand-400 ring-2 ring-brand-100" : (risk ?? 0) >= 70 ? "border-rose-300" : "border-slate-200")}>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm font-semibold"><span className="live-dot h-2 w-2 rounded-full bg-rose-500" /> {call.customer_name}</span>
                    <Badge tone={call.channel === "chat" ? "sky" : "slate"}>{call.channel}</Badge>
                  </div>
                  <div className="mt-1 text-xs text-slate-500">{call.agent?.name ?? "Virtual assistant (Vaani)"} · {call.language} · {call.intent_label ?? "detecting intent"}</div>
                  <div className="mt-3 grid grid-cols-3 items-center gap-2 text-xs">
                    <div className="col-span-2"><span className="text-slate-500">Risk</span><RiskBar value={risk ?? call.escalation_risk} /></div>
                    <div className="text-right"><span className="block text-slate-500">QA</span><QaScore score={call.qa_score} /></div>
                  </div>
                  <div className="mt-2 flex items-center gap-2"><SentimentBadge label={call.sentiment_label} value={sentiment ?? call.sentiment_end} /></div>
                  {last && <p className="mt-2 line-clamp-2 text-xs text-slate-600"><b className="uppercase">{last.speaker}:</b> {last.text}</p>}
                </button>
              ))}
            </div>
          )}
          {focus && rows[focus] && <ListenIn callId={focus} onClose={() => setFocus(null)} />}
        </div>

        <div className="space-y-4">
          <Card title={<span className="flex items-center gap-2"><AlertTriangle className="h-4 w-4 text-rose-500" /> Escalation alerts</span>}>
            {alerts.length === 0 ? <Empty>Alerts fire when a live call crosses risk 70.</Empty> : (
              <ul className="space-y-2">
                {alerts.map((a, i) => (
                  <li key={i} className="fade-in rounded-lg bg-rose-50 p-2 text-xs text-rose-800">
                    <div className="font-semibold">{a.title}</div>
                    <div>{a.message}</div>
                    <div className="mt-1 text-[10px] text-rose-500">{fmtDate(a.at)}</div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title={<span className="flex items-center gap-2"><PhoneIncoming className="h-4 w-4 text-brand-600" /> Callback queue ({pending.length})</span>}>
            {pending.length === 0 ? <Empty>No pending callbacks.</Empty> : (
              <ul className="space-y-2">
                {pending.map((c) => (
                  <li key={c.id} className="rounded-lg border border-slate-200 p-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-800">{c.name} <span className="font-normal text-slate-500">{c.phone}</span></span>
                      {c.priority === "high" ? <Badge tone="rose">high</Badge> : <Badge>normal</Badge>}
                    </div>
                    <p className="mt-1 text-slate-600">{c.reason || "No reason given"}</p>
                    <div className="mt-2 flex items-center justify-between">
                      <span className="text-slate-400">{fmtDate(c.created_at)} · {c.status}</span>
                      <span className="flex gap-1">
                        {c.status === "pending" && <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => api.updateCallback(c.id, "scheduled")}>Schedule</Button>}
                        <Button className="px-2 py-1 text-xs" onClick={() => api.updateCallback(c.id, "done")}><PhoneCall className="h-3 w-3" /> Done</Button>
                      </span>
                    </div>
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

function ListenIn({ callId, onClose }: { callId: string; onClose: () => void }) {
  const [utterances, setUtterances] = useState<Utterance[]>([]);
  const [insights, setInsights] = useState<Insights | null>(null);
  useSocket(`/ws/calls/${callId}`, (msg) => {
    if (msg.type === "snapshot") setUtterances(msg.call.utterances);
    if (msg.type === "utterance") setUtterances((u) => [...u, msg.utterance]);
    if (msg.type === "insights") setInsights(msg.insights);
  });
  return (
    <Card title={<span className="flex items-center gap-2"><Ear className="h-4 w-4" /> Listening in</span>} action={<Button variant="ghost" onClick={onClose}>Close</Button>}>
      <div className="max-h-80 space-y-2 overflow-y-auto">
        {utterances.map((u) => (
          <p key={u.seq} className="fade-in text-sm"><b className={clsx("text-xs uppercase", u.speaker === "customer" ? "text-slate-700" : "text-brand-600")}>{u.speaker}</b> {u.text}</p>
        ))}
      </div>
      {insights?.suggestions[0] && <p className="mt-3 rounded-lg bg-amber-50 p-2 text-xs text-amber-800"><b>Agent is being coached:</b> {insights.suggestions[0].title}</p>}
    </Card>
  );
}
