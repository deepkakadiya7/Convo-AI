import clsx from "clsx";
import { BookOpen, Check, Circle, Lightbulb, Mic, MicOff, PhoneOff, Play, Send, ShieldAlert, Sparkles, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Line, LineChart, ReferenceLine, ResponsiveContainer, YAxis } from "recharts";
import { Badge, Button, Card, Empty, ErrorNote, Gauge, PageHeader, QaScore, SentimentBadge, inputClass } from "../components/ui";
import { api, type CallDetail, type CallSummary, type Insights, type Scenario, type Speaker, type Utterance } from "../lib/api";
import { LANGUAGES, fmtOffset } from "../lib/format";
import { useAsync, useSocket, useStreamingSpeech } from "../lib/hooks";

const PRIORITY_STYLE = { high: "border-rose-200 bg-rose-50", medium: "border-amber-200 bg-amber-50", low: "border-slate-200 bg-slate-50" };

export default function Console() {
  const agents = useAsync(() => api.agents(), []);
  const scenarios = useAsync(() => api.scenarios(), []);
  const [agentId, setAgentId] = useState("");
  const [customer, setCustomer] = useState("Walk-in caller");
  const [language, setLanguage] = useState("en-IN");
  const [call, setCall] = useState<CallSummary | null>(null);
  const [utterances, setUtterances] = useState<Utterance[]>([]);
  const [insights, setInsights] = useState<Insights | null>(null);
  const [ended, setEnded] = useState<CallDetail | null>(null);
  const [speaker, setSpeaker] = useState<Speaker>("agent");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const stopPlayback = useRef(false);
  const transcriptEnd = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!agentId && agents.data?.length) setAgentId(agents.data[0]!.id);
  }, [agents.data, agentId]);

  const socket = useSocket(call && !ended ? `/ws/calls/${call.id}` : null, (msg) => {
    if (msg.type === "snapshot") setUtterances(msg.call.utterances);
    if (msg.type === "utterance") setUtterances((u) => (u.some((x) => x.seq === msg.utterance.seq) ? u : [...u, msg.utterance]));
    if (msg.type === "insights") setInsights(msg.insights);
    if (msg.type === "call_ended") {
      setEnded(msg.call);
      setPlaying(null);
    }
    if (msg.type === "error") setError(msg.message);
  });

  const speech = useStreamingSpeech(language, (text) => socket.send({ type: "utterance", speaker: speakerRef.current, text }));
  const speakerRef = useRef(speaker);
  speakerRef.current = speaker;

  useEffect(() => {
    transcriptEnd.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [utterances.length]);

  const reset = () => {
    stopPlayback.current = true;
    speech.stop();
    setCall(null);
    setUtterances([]);
    setInsights(null);
    setEnded(null);
    setError(null);
    setPlaying(null);
  };

  const start = async (name = customer, lang = language) => {
    reset();
    try {
      const c = await api.startCall({ agent_id: agentId || undefined, customer_name: name, language: lang, customer_phone: "+91 98" + Math.floor(10000000 + Math.random() * 89999999) });
      setCall(c);
      return c;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return null;
    }
  };

  const waitOpen = async () => {
    for (let i = 0; i < 60; i++) {
      if (socket.send({ type: "ping" })) return true;
      await new Promise((r) => setTimeout(r, 150));
    }
    return false;
  };

  const runScenario = async (s: Scenario) => {
    setLanguage(s.language);
    setCustomer(s.customer_name);
    const c = await start(s.customer_name, s.language);
    if (!c) return;
    stopPlayback.current = false;
    setPlaying(s.id);
  };

  // Drive scenario playback once the socket for the new call is open.
  useEffect(() => {
    if (!playing || !call) return;
    const s = scenarios.data?.find((x) => x.id === playing);
    if (!s) return;
    let cancelled = false;
    (async () => {
      if (!(await waitOpen())) return setError("Could not connect to the live call stream.");
      for (const [who, text] of s.script) {
        if (cancelled || stopPlayback.current) return;
        socket.send({ type: "utterance", speaker: who, text });
        await new Promise((r) => setTimeout(r, Math.min(3200, 900 + text.length * 22)));
      }
      if (!cancelled && !stopPlayback.current) socket.send({ type: "end" });
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, call?.id]);

  const sendDraft = () => {
    const text = draft.trim();
    if (!text) return;
    if (socket.send({ type: "utterance", speaker, text })) setDraft("");
    else setError("Live stream not connected yet. Try again in a moment.");
  };

  const endCall = () => {
    stopPlayback.current = true;
    speech.stop();
    socket.send({ type: "end" });
  };

  const live = call && !ended;
  const qaChecklist = insights?.qa.checklist ?? [];

  return (
    <div>
      <PageHeader
        title="Agent console"
        subtitle="Live captions, sentiment, intent, a running QA scorecard and next-best-action coaching on every utterance."
        actions={live ? (
          <>
            <Badge tone={socket.status === "open" ? "green" : "amber"}>{socket.status === "open" ? "stream connected" : socket.status}</Badge>
            <Button variant="danger" onClick={endCall}><PhoneOff className="h-4 w-4" /> End call</Button>
          </>
        ) : null}
      />

      {error && <div className="mb-4"><ErrorNote error={error} /></div>}

      {!call && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Watch a demo call">
            <p className="mb-4 text-sm text-slate-500">Plays a scripted call through the real-time pipeline exactly as if both sides were speaking.</p>
            <div className="grid gap-3">
              {(scenarios.data ?? []).map((s) => (
                <button key={s.id} onClick={() => runScenario(s)} className="group flex items-start gap-3 rounded-lg border border-slate-200 p-3 text-left transition hover:border-brand-300 hover:bg-brand-50/40">
                  <span className="mt-0.5 rounded-full bg-brand-600 p-1.5 text-white"><Play className="h-3.5 w-3.5" /></span>
                  <span>
                    <span className="flex items-center gap-2 text-sm font-medium text-slate-800">{s.title} <Badge tone="sky">{s.language}</Badge></span>
                    <span className="mt-0.5 block text-xs text-slate-500">{s.description}</span>
                  </span>
                </button>
              ))}
            </div>
          </Card>
          <Card title="Take a real call">
            <div className="grid gap-3 text-sm">
              <label className="grid gap-1"><span className="text-slate-600">Agent</span>
                <select className={inputClass} value={agentId} onChange={(e) => setAgentId(e.target.value)}>
                  {(agents.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name} ({a.team})</option>)}
                </select>
              </label>
              <label className="grid gap-1"><span className="text-slate-600">Customer name</span>
                <input className={inputClass} value={customer} onChange={(e) => setCustomer(e.target.value)} maxLength={80} />
              </label>
              <label className="grid gap-1"><span className="text-slate-600">Call language (speech recognition)</span>
                <select className={inputClass} value={language} onChange={(e) => setLanguage(e.target.value)}>
                  {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
                </select>
              </label>
              <p className="text-xs text-slate-500">Speak into your microphone (Chrome or Edge) and switch the speaker toggle between agent and customer, or type utterances. Everything streams over a WebSocket to the AI pipeline.</p>
              <Button onClick={() => start()} disabled={!agents.data}><Mic className="h-4 w-4" /> Start live call</Button>
            </div>
          </Card>
        </div>
      )}

      {call && (
        <div className="grid gap-6 xl:grid-cols-5">
          <div className="space-y-4 xl:col-span-3">
            <Card
              title={<span className="flex items-center gap-2">{live && <span className="live-dot h-2 w-2 rounded-full bg-rose-500" />}{call.customer_name} <span className="font-normal text-slate-400">· {call.customer_phone} · {call.language}</span></span>}
              action={insights?.intent.key && <Badge tone="brand">{insights.intent.key.replace(/_/g, " ")} · {(insights.intent.confidence * 100).toFixed(0)}%</Badge>}
              bodyClass="p-0"
            >
              <div className="h-[460px] space-y-3 overflow-y-auto p-4">
                {utterances.length === 0 && <Empty>{playing ? "Connecting the call..." : "Waiting for the first words. Use the mic or type below."}</Empty>}
                {utterances.map((u) => <Bubble key={u.seq} u={u} />)}
                {speech.interim && <div className="ml-auto max-w-[80%] rounded-xl bg-slate-100 px-3 py-2 text-sm italic text-slate-500">{speech.interim}...</div>}
                <div ref={transcriptEnd} />
              </div>
              {live && (
                <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 p-3">
                  <div className="flex rounded-lg bg-slate-100 p-1 text-xs font-medium">
                    {(["agent", "customer"] as const).map((s) => (
                      <button key={s} onClick={() => setSpeaker(s)} className={clsx("rounded-md px-3 py-1.5 capitalize", speaker === s ? "bg-white shadow text-slate-900" : "text-slate-500")}>{s}</button>
                    ))}
                  </div>
                  {speech.supported && (
                    <Button variant={speech.listening ? "danger" : "secondary"} onClick={speech.listening ? speech.stop : speech.start} disabled={!!playing}>
                      {speech.listening ? <><MicOff className="h-4 w-4" /> Stop mic</> : <><Mic className="h-4 w-4" /> Mic</>}
                    </Button>
                  )}
                  <input className={clsx(inputClass, "min-w-48 flex-1")} placeholder={`Type what the ${speaker} says...`} value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => e.key === "Enter" && sendDraft()} disabled={!!playing} />
                  <Button onClick={sendDraft} disabled={!draft.trim() || !!playing}><Send className="h-4 w-4" /></Button>
                  {playing && <Button variant="secondary" onClick={() => { stopPlayback.current = true; setPlaying(null); }}><Square className="h-4 w-4" /> Stop demo</Button>}
                  {speech.error && <p className="w-full text-xs text-rose-600">{speech.error}</p>}
                  {!speech.supported && <p className="w-full text-xs text-slate-500">Live microphone captions need Chrome or Edge; typing works everywhere.</p>}
                </div>
              )}
            </Card>

            {ended && <EndedSummary call={ended} onNew={reset} />}
          </div>

          <div className="space-y-4 xl:col-span-2">
            <Card title="Live call health">
              <div className="grid grid-cols-2 gap-2">
                <Gauge value={insights?.risk.value ?? 0} label="Escalation risk" sub={insights?.risk.reason ?? "no risk signals"} />
                <div className="flex flex-col items-center justify-center">
                  <QaScore score={insights?.qa.score ?? null} grade={insights?.qa.grade} size="lg" />
                  <span className="mt-1 text-xs font-medium text-slate-600">Live QA score</span>
                  {insights?.talk_ratio != null && <span className="text-[11px] text-slate-400">agent talk ratio {(insights.talk_ratio * 100).toFixed(0)}%</span>}
                </div>
              </div>
              <div className="mt-3">
                <div className="mb-1 flex items-center justify-between text-xs text-slate-500">
                  <span>Customer sentiment</span>
                  {insights && <SentimentBadge label={insights.sentiment.label} value={insights.sentiment.current} />}
                </div>
                <div className="h-20">
                  <ResponsiveContainer>
                    <LineChart data={insights?.sentiment.timeline ?? []}>
                      <YAxis domain={[-1, 1]} hide />
                      <ReferenceLine y={0} stroke="#cbd5e1" strokeDasharray="3 3" />
                      <Line dataKey="value" stroke="#4f46e5" strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </Card>

            <Card title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-brand-600" /> Agent assist</span>}>
              {!insights?.suggestions.length ? <Empty>Coaching tips appear here as the call unfolds.</Empty> : (
                <ul className="space-y-2">
                  {insights.suggestions.map((s, i) => (
                    <li key={`${s.title}-${i}`} className={clsx("fade-in rounded-lg border p-3", PRIORITY_STYLE[s.priority])}>
                      <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
                        {s.type === "compliance" ? <ShieldAlert className="h-4 w-4 text-rose-600" /> : <Lightbulb className="h-4 w-4 text-amber-600" />}
                        {s.title}
                      </div>
                      <p className="mt-1 text-xs text-slate-600">{s.message}</p>
                    </li>
                  ))}
                </ul>
              )}
              {!!insights?.articles.length && (
                <div className="mt-4">
                  <div className="mb-2 flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-500"><BookOpen className="h-3.5 w-3.5" /> Suggested knowledge</div>
                  <ul className="space-y-2">
                    {insights.articles.map((a) => (
                      <li key={a.id} className="rounded-lg border border-slate-200 p-2">
                        <div className="text-xs font-medium text-slate-800">{a.title} <span className="font-normal text-slate-400">· {(a.score * 100).toFixed(0)}% match</span></div>
                        <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{a.snippet}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </Card>

            <Card title="QA checklist (live)">
              {!qaChecklist.length ? <Empty>Criteria tick off as the agent meets them.</Empty> : (
                <ul className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                  {qaChecklist.map((c) => (
                    <li key={c.key} className="flex items-center gap-2 text-xs">
                      {c.passed === true ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : c.passed === false ? <X className="h-3.5 w-3.5 text-rose-500" /> : <Circle className="h-3.5 w-3.5 text-slate-300" />}
                      <span className={clsx(c.passed === null && "text-slate-400")}>{c.name}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

function Bubble({ u }: { u: Utterance }) {
  const agent = u.speaker !== "customer";
  return (
    <div className={clsx("fade-in flex", agent ? "justify-start" : "justify-end")}>
      <div className={clsx("max-w-[80%] rounded-xl px-3 py-2 text-sm", agent ? "bg-brand-50 text-slate-800" : "bg-white text-slate-800 ring-1 ring-slate-200")}>
        <div className="mb-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
          <span className="font-semibold uppercase">{u.speaker}</span>
          <span>{fmtOffset(u.offset_ms)}</span>
          {u.speaker === "customer" && <SentimentBadge label={u.sentiment_label} value={u.sentiment} />}
          {u.intent && <Badge tone="brand">{u.intent.replace(/_/g, " ")}</Badge>}
          {u.pii && <Badge tone="rose"><ShieldAlert className="h-3 w-3" /> PII redacted</Badge>}
        </div>
        {u.text}
      </div>
    </div>
  );
}

function EndedSummary({ call, onNew }: { call: CallDetail; onNew: () => void }) {
  return (
    <Card title="Post-call analysis" action={<div className="flex gap-2"><Link to={`/calls/${call.id}`}><Button variant="secondary">Full scorecard</Button></Link><Button onClick={onNew}>New call</Button></div>}>
      <div className="flex flex-wrap items-center gap-3">
        <QaScore score={call.qa_score} grade={call.qa_grade} size="lg" />
        {call.resolved ? <Badge tone="green">resolved</Badge> : <Badge tone="amber">follow-up needed</Badge>}
        {call.escalated && <Badge tone="rose">escalated: {call.escalation_reason}</Badge>}
        {call.tags.map((t) => <Badge key={t}>{t}</Badge>)}
      </div>
      <p className="mt-3 text-sm text-slate-700">{call.summary}</p>
      {call.action_items.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-600">{call.action_items.map((a, i) => <li key={i}>{a}</li>)}</ul>
      )}
      {call.qa && call.qa.critical_failures.length > 0 && (
        <p className="mt-3 rounded-lg bg-rose-50 p-2 text-xs text-rose-700">Critical compliance failures: {call.qa.critical_failures.join(", ")}. Score capped at 50.</p>
      )}
    </Card>
  );
}
