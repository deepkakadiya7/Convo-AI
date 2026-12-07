import clsx from "clsx";
import { ArrowLeft, Check, Minus, ShieldAlert, X } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Area, AreaChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, ErrorNote, PageHeader, QaScore, SentimentBadge, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { fmtDate, fmtDuration, fmtOffset, scoreColor } from "../lib/format";
import { useAsync } from "../lib/hooks";

export default function CallDetailPage() {
  const { id = "" } = useParams();
  const call = useAsync(() => api.call(id), [id]);
  const [highlight, setHighlight] = useState<number | null>(null);

  if (call.error) return <ErrorNote error={call.error} onRetry={call.reload} />;
  if (!call.data) return <Spinner />;
  const c = call.data;
  const timeline = c.utterances.filter((u) => u.speaker === "customer").map((u) => ({ t: fmtOffset(u.offset_ms), value: u.sentiment }));

  const jump = (seq: number | null) => {
    if (seq == null) return;
    setHighlight(seq);
    document.getElementById(`u-${seq}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  return (
    <div>
      <Link to="/calls" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" /> Call history</Link>
      <PageHeader
        title={`${c.customer_name}`}
        subtitle={<>{c.agent?.name ?? "Virtual assistant"} · {c.channel} · {c.language} · {fmtDate(c.started_at)} · {fmtDuration(c.duration_sec)}{c.status === "live" && " · LIVE"}</>}
        actions={<div className="flex flex-wrap gap-2">
          {c.intent_label && <Badge tone="brand">{c.intent_label}{c.intent_confidence ? ` · ${(c.intent_confidence * 100).toFixed(0)}%` : ""}</Badge>}
          {c.escalated ? <Badge tone="rose">escalated: {c.escalation_reason}</Badge> : c.resolved ? <Badge tone="green">resolved</Badge> : <Badge tone="amber">follow-up needed</Badge>}
          {c.csat && <Badge tone="sky">CSAT {c.csat}/5</Badge>}
        </div>}
      />

      <div className="grid gap-6 xl:grid-cols-5">
        <div className="space-y-6 xl:col-span-2">
          <Card title="AI summary">
            <p className="text-sm text-slate-700">{c.summary ?? "Summary is generated when the call ends."}</p>
            {c.action_items.length > 0 && (<>
              <h4 className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Action items</h4>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-600">{c.action_items.map((a, i) => <li key={i}>{a}</li>)}</ul>
            </>)}
            <div className="mt-4 flex flex-wrap gap-1">{c.tags.map((t) => <Badge key={t}>{t}</Badge>)}<Badge>engine: {c.analysis_engine}</Badge><Badge tone="sky">source: {c.source}</Badge>{c.pii_redactions > 0 && <Badge tone="rose">{c.pii_redactions} PII redactions</Badge>}</div>
          </Card>

          {(c.disposition || c.agent_notes) && (
            <Card title="Agent wrap-up" action={c.disposition && <Badge tone="brand">{c.disposition}</Badge>}>
              <p className="whitespace-pre-wrap text-sm text-slate-700">{c.agent_notes || "No notes."}</p>
            </Card>
          )}

          {c.qa && (
            <Card title="QA scorecard" action={<QaScore score={c.qa.score} grade={c.qa.grade} />}>
              {c.qa.critical_failures.length > 0 && <p className="mb-3 flex items-center gap-2 rounded-lg bg-rose-50 p-2 text-xs text-rose-700"><ShieldAlert className="h-4 w-4" /> Critical failure: {c.qa.critical_failures.join(", ")} (score capped at 50)</p>}
              <div className="space-y-4">
                {c.qa.sections.map((s) => (
                  <div key={s.key}>
                    <div className="mb-1 flex items-center justify-between text-sm">
                      <span className="font-medium text-slate-700">{s.name} <span className="text-xs font-normal text-slate-400">weight {s.weight}%</span></span>
                      <span className={clsx("font-semibold tabular-nums", scoreColor(s.score))}>{s.score ?? "N/A"}</span>
                    </div>
                    <ul className="space-y-1">
                      {c.qa!.criteria.filter((r) => r.section === s.key).map((r) => (
                        <li key={r.key}>
                          <button onClick={() => jump(r.evidence_seq)} disabled={r.evidence_seq == null} className="flex w-full items-start gap-2 rounded-md px-1 py-1 text-left text-xs hover:bg-slate-50 disabled:cursor-default">
                            {r.passed === true ? <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" /> : r.passed === false ? <X className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-500" /> : <Minus className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-300" />}
                            <span className="flex-1">
                              <span className="font-medium text-slate-700">{r.name}</span>{r.critical && <span className="ml-1 text-rose-500">(critical)</span>}
                              <span className="block text-slate-500">{r.reason}{r.evidence_seq != null && <span className="text-brand-600"> · view evidence</span>}</span>
                            </span>
                            <span className="tabular-nums text-slate-400">{r.score == null ? "N/A" : Math.round(r.score * 100)}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-6 xl:col-span-3">
          <Card title="Customer sentiment over the call">
            <div className="h-40">
              <ResponsiveContainer>
                <AreaChart data={timeline}>
                  <defs><linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#6366f1" stopOpacity={0.35} /><stop offset="100%" stopColor="#6366f1" stopOpacity={0} /></linearGradient></defs>
                  <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#64748b" }} />
                  <YAxis domain={[-1, 1]} tick={{ fontSize: 10, fill: "#64748b" }} width={30} />
                  <ReferenceLine y={0} stroke="#cbd5e1" strokeDasharray="3 3" />
                  <Tooltip />
                  <Area dataKey="value" stroke="#4f46e5" fill="url(#sg)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card title="Transcript" bodyClass="p-0">
            <div className="max-h-[640px] divide-y divide-slate-50 overflow-y-auto">
              {c.utterances.map((u) => (
                <div key={u.seq} id={`u-${u.seq}`} className={clsx("flex gap-3 px-4 py-2 transition", highlight === u.seq && "bg-amber-50")}>
                  <span className="w-12 shrink-0 pt-0.5 text-xs tabular-nums text-slate-400">{fmtOffset(u.offset_ms)}</span>
                  <div className="flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-[11px]">
                      <span className={clsx("font-semibold uppercase", u.speaker === "customer" ? "text-slate-700" : "text-brand-600")}>{u.speaker}</span>
                      {u.speaker === "customer" && <SentimentBadge label={u.sentiment_label} value={u.sentiment} />}
                      {u.intent && <Badge tone="brand">{u.intent.replace(/_/g, " ")}</Badge>}
                      {u.pii && <Badge tone="rose">PII: {u.pii.join(", ")}</Badge>}
                    </div>
                    <p className="mt-0.5 text-sm text-slate-700">{u.text}</p>
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
