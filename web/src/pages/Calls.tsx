import { FileUp, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, QaScore, SentimentBadge, Spinner, inputClass } from "../components/ui";
import { api } from "../lib/api";
import { fmtDate, fmtDuration } from "../lib/format";
import { useAuth } from "../lib/auth";
import { useAsync } from "../lib/hooks";

const PAGE = 20;
const SAMPLE = `Agent: Hello, thank you for calling. My name is Riya, how can I help?
Customer: My order hasn't arrived and it was supposed to come on Monday.
Agent: I'm sorry about that. Could you share the order ID to verify?
Customer: It's 88213.
Agent: I've raised a non-delivery claim and a replacement will be dispatched within 48 hours.
Customer: Okay, that works, thanks.
Agent: Is there anything else I can help you with? Have a great day.`;

export default function Calls() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const agents = useAsync(() => (user?.role === "agent" ? Promise.resolve([]) : api.agents().then((l) => l.filter((a) => a.role === "agent"))), []);
  const intents = useAsync(() => api.intents(), []);
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState({ intent: "", sentiment: "", agent_id: "", escalated: "", sort: "recent" });
  const [page, setPage] = useState(0);
  const [showImport, setShowImport] = useState(false);
  const [transcript, setTranscript] = useState(SAMPLE);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => { setQuery(q); setPage(0); }, 300);
    return () => clearTimeout(t);
  }, [q]);

  const calls = useAsync(() => api.calls({ q: query, ...filters, escalated: filters.escalated || undefined, status: "completed", limit: PAGE, offset: page * PAGE }), [query, filters, page]);
  const set = (k: keyof typeof filters) => (e: React.ChangeEvent<HTMLSelectElement>) => { setFilters((f) => ({ ...f, [k]: e.target.value })); setPage(0); };

  const doImport = async () => {
    setImporting(true);
    setImportError(null);
    try {
      const call = await api.importTranscript({ transcript, customer_name: "Imported call" });
      navigate(`/calls/${call.id}`);
    } catch (e) {
      setImportError(e instanceof Error ? e.message : String(e));
    } finally {
      setImporting(false);
    }
  };

  const total = calls.data?.total ?? 0;
  return (
    <div>
      <PageHeader title="Call history" subtitle="Search every transcript, summary and customer. Filter by AI-detected intent, sentiment and escalation."
        actions={<Button variant="secondary" onClick={() => setShowImport(!showImport)}><FileUp className="h-4 w-4" /> Analyse a transcript</Button>} />

      {showImport && (
        <Card title="Analyse a recorded call" className="mb-6">
          <p className="mb-2 text-xs text-slate-500">Paste a transcript with "Agent:" and "Customer:" labels. It runs through the same pipeline as a live call: PII redaction, sentiment, intent, QA scorecard and summary.</p>
          <textarea className={`${inputClass} h-40 font-mono text-xs`} value={transcript} onChange={(e) => setTranscript(e.target.value)} />
          {importError && <p className="mt-2 text-xs text-rose-600">{importError}</p>}
          <div className="mt-3 flex justify-end"><Button onClick={doImport} disabled={importing}>{importing ? "Analysing..." : "Analyse"}</Button></div>
        </Card>
      )}

      <Card bodyClass="p-0">
        <div className="flex flex-wrap gap-2 border-b border-slate-100 p-3">
          <div className="relative min-w-60 flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input className={`${inputClass} pl-9`} placeholder='Search transcripts, e.g. "refund", "router", a customer name...' value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <select className="rounded-lg border border-slate-300 px-2 text-sm" value={filters.intent} onChange={set("intent")}>
            <option value="">All intents</option>
            {(intents.data ?? []).map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
          </select>
          <select className="rounded-lg border border-slate-300 px-2 text-sm" value={filters.sentiment} onChange={set("sentiment")}>
            <option value="">Any sentiment</option><option value="positive">Positive</option><option value="neutral">Neutral</option><option value="negative">Negative</option>
          </select>
          {user?.role !== "agent" && <select className="rounded-lg border border-slate-300 px-2 text-sm" value={filters.agent_id} onChange={set("agent_id")}>
            <option value="">All agents</option>
            {(agents.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>}
          <select className="rounded-lg border border-slate-300 px-2 text-sm" value={filters.escalated} onChange={set("escalated")}>
            <option value="">Escalated?</option><option value="true">Escalated</option><option value="false">Not escalated</option>
          </select>
          <select className="rounded-lg border border-slate-300 px-2 text-sm" value={filters.sort} onChange={set("sort")}>
            <option value="recent">Most recent</option><option value="qa_asc">Lowest QA first</option><option value="qa_desc">Highest QA first</option><option value="risk">Highest risk</option>
          </select>
        </div>
        {calls.error ? <div className="p-4"><ErrorNote error={calls.error} onRetry={calls.reload} /></div> : !calls.data ? <Spinner /> : calls.data.items.length === 0 ? <div className="p-4"><Empty>No calls match.</Empty></div> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="px-4 py-2">Customer</th><th className="px-4 py-2">Agent</th><th className="px-4 py-2">Intent</th><th className="px-4 py-2">Sentiment</th><th className="px-4 py-2">QA</th><th className="px-4 py-2">Outcome</th><th className="px-4 py-2">Duration</th><th className="px-4 py-2">When</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {calls.data.items.map((c) => (
                  <tr key={c.id} className="cursor-pointer hover:bg-slate-50" onClick={() => navigate(`/calls/${c.id}`)}>
                    <td className="px-4 py-2"><Link to={`/calls/${c.id}`} className="font-medium text-slate-800 hover:text-brand-600">{c.customer_name}</Link><div className="text-xs text-slate-400">{c.channel} · {c.language}</div></td>
                    <td className="px-4 py-2 text-slate-600">{c.agent?.name ?? "Virtual assistant"}</td>
                    <td className="px-4 py-2 text-slate-600">{c.intent_label ?? "-"}</td>
                    <td className="px-4 py-2"><SentimentBadge label={c.sentiment_label} /></td>
                    <td className="px-4 py-2"><QaScore score={c.qa_score} grade={c.qa_grade} /></td>
                    <td className="px-4 py-2">{c.escalated ? <Badge tone="rose">escalated</Badge> : c.resolved ? <Badge tone="green">resolved</Badge> : <Badge tone="amber">follow-up</Badge>}</td>
                    <td className="px-4 py-2 tabular-nums text-slate-600">{fmtDuration(c.duration_sec)}</td>
                    <td className="whitespace-nowrap px-4 py-2 text-slate-500">{fmtDate(c.started_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex items-center justify-between border-t border-slate-100 p-3 text-sm text-slate-500">
          <span>{total} calls</span>
          <span className="flex gap-2">
            <Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button variant="secondary" disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>Next</Button>
          </span>
        </div>
      </Card>
    </div>
  );
}
