import { AlertTriangle, CheckCircle2, Clock, Gauge as GaugeIcon, Headphones, PhoneCall, ShieldAlert, Smile } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, Empty, ErrorNote, Kpi, PageHeader, RiskBar, SentimentBadge, Spinner } from "../components/ui";
import { api, type CallSummary } from "../lib/api";
import { fmtDuration, fmtShortDate } from "../lib/format";
import { useAuth } from "../lib/auth";
import { useEvent } from "../lib/events";
import { useAsync } from "../lib/hooks";

const SENT_COLORS: Record<string, string> = { positive: "#10b981", neutral: "#94a3b8", negative: "#f43f5e" };

interface Alert { title: string; message: string; at: string; call_id: string }

export default function Dashboard() {
  const { user, org } = useAuth();
  const [params] = useSearchParams();
  const manager = user?.role !== "agent";
  const [days, setDays] = useState(30);
  const overview = useAsync(() => api.overview(days), [days]);
  const live = useAsync(() => api.liveCalls(), []);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const refreshTimer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEvent((msg) => {
    if (msg.type === "call_started" || msg.type === "call_update") {
      live.setData((prev) => {
        const list = prev ?? [];
        const call: CallSummary = msg.call;
        return list.some((c) => c.id === call.id) ? list.map((c) => (c.id === call.id ? call : c)) : [call, ...list];
      });
    }
    if (msg.type === "call_ended") {
      live.setData((prev) => (prev ?? []).filter((c) => c.id !== msg.call.id));
      clearTimeout(refreshTimer.current);
      refreshTimer.current = setTimeout(() => void overview.reload(), 800);
    }
    if (msg.type === "alert") setAlerts((a) => [msg as Alert, ...a].slice(0, 6));
  });
  useEffect(() => () => clearTimeout(refreshTimer.current), []);

  if (overview.error) return <ErrorNote error={overview.error} onRetry={overview.reload} />;
  if (!overview.data) return <Spinner label="Loading dashboard..." />;
  const { kpis, daily, intents, sentiment, languages } = overview.data;
  const liveCalls = live.data ?? [];

  return (
    <div className="space-y-6">
      {params.get("welcome") && (
        <div className="rounded-xl border border-brand-100 bg-gradient-to-r from-brand-50 to-white p-5">
          <h2 className="font-semibold text-slate-900">Welcome to {org?.name}'s workspace</h2>
          <ol className="mt-2 grid gap-2 text-sm text-slate-600 md:grid-cols-4">
            <li>1. <Link className="font-medium text-brand-600" to="/team">Add your agents and supervisors</Link></li>
            <li>2. <Link className="font-medium text-brand-600" to="/knowledge">Edit the starter knowledge base</Link></li>
            <li>3. <Link className="font-medium text-brand-600" to="/console">Take your first live call</Link></li>
            <li>4. <Link className="font-medium text-brand-600" to="/settings">Connect your dialer via API key</Link></li>
          </ol>
        </div>
      )}
      <PageHeader
        title={manager ? "Contact centre overview" : `Hi ${user?.name.split(" ")[0]}, here's your performance`}
        subtitle={manager ? "Every call is transcribed, scored and analysed by the AI pipeline in real time." : "Your calls, QA scores and customer sentiment. Only you and your supervisors see these."}
        actions={
          <>
            <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
            <Link to="/console"><Button><PhoneCall className="h-4 w-4" /> Start a live call</Button></Link>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Calls analysed" value={kpis.total_calls.toLocaleString()} icon={<Headphones className="h-4 w-4" />} tone="brand" hint={`${kpis.live_calls} live now`} />
        <Kpi label="Avg QA score" value={kpis.avg_qa ?? "-"} icon={<GaugeIcon className="h-4 w-4" />} tone="brand" hint="17-criterion scorecard" />
        <Kpi label="CSAT" value={kpis.avg_csat ? `${kpis.avg_csat} / 5` : "-"} icon={<Smile className="h-4 w-4" />} tone="green" hint="post-call survey" />
        <Kpi label="Resolution rate" value={`${kpis.resolution_rate}%`} icon={<CheckCircle2 className="h-4 w-4" />} tone="green" hint="resolved on first contact" />
        <Kpi label="Escalation rate" value={`${kpis.escalation_rate}%`} icon={<AlertTriangle className="h-4 w-4" />} tone="amber" hint={`${kpis.pending_callbacks} callbacks pending`} />
        <Kpi label="Avg handle time" value={fmtDuration(kpis.avg_handle_time_sec)} icon={<Clock className="h-4 w-4" />} hint={<span className="inline-flex items-center gap-1"><ShieldAlert className="h-3 w-3" /> {kpis.compliance_flags} compliance flags</span>} />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="Call volume and quality" className="xl:col-span-2">
          <div className="h-72">
            <ResponsiveContainer>
              <ComposedChart data={daily} margin={{ left: -10, right: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="date" tickFormatter={fmtShortDate} tick={{ fontSize: 11, fill: "#64748b" }} minTickGap={24} />
                <YAxis yAxisId="calls" tick={{ fontSize: 11, fill: "#64748b" }} allowDecimals={false} />
                <YAxis yAxisId="qa" orientation="right" domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip labelFormatter={(v) => fmtShortDate(String(v))} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar yAxisId="calls" dataKey="calls" name="Calls" fill="#c7d2fe" radius={[4, 4, 0, 0]} />
                <Line yAxisId="qa" dataKey="avg_qa" name="Avg QA" stroke="#4f46e5" strokeWidth={2} dot={false} connectNulls />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title={<span className="flex items-center gap-2">Live calls <span className="live-dot h-2 w-2 rounded-full bg-rose-500" /></span>} action={manager ? <Link to="/floor" className="text-xs font-medium text-brand-600">Open live floor</Link> : undefined}>
          {liveCalls.length === 0 ? (
            <Empty>No calls in progress. <Link to="/console" className="ml-1 font-medium text-brand-600">Start one</Link></Empty>
          ) : (
            <ul className="space-y-3">
              {liveCalls.slice(0, 5).map((c) => (
                <li key={c.id} className="fade-in rounded-lg border border-slate-100 p-3">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{c.customer_name}</span>
                    <SentimentBadge label={c.sentiment_label} />
                  </div>
                  <div className="mt-1 text-xs text-slate-500">{c.agent?.name ?? "Virtual assistant"} · {c.intent_label ?? "detecting intent..."}</div>
                  <div className="mt-2"><RiskBar value={c.escalation_risk} /></div>
                </li>
              ))}
            </ul>
          )}
          {alerts.length > 0 && (
            <div className="mt-4 space-y-2">
              {alerts.map((a, i) => (
                <div key={i} className="fade-in rounded-lg bg-rose-50 p-2 text-xs text-rose-700"><b>{a.title}</b><br />{a.message}</div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Why customers call (AI-detected intent)" className="lg:col-span-2">
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={intents} layout="vertical" margin={{ left: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} allowDecimals={false} />
                <YAxis type="category" dataKey="label" width={130} tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip />
                <Bar dataKey="count" name="Calls" fill="#6366f1" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Customer sentiment at call end">
          <div className="h-56">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={sentiment} dataKey="count" nameKey="label" innerRadius={55} outerRadius={85} paddingAngle={2}>
                  {sentiment.map((s) => <Cell key={s.label} fill={SENT_COLORS[s.label]} />)}
                </Pie>
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap gap-1">
            {languages.map((l) => <Badge key={l.language} tone="sky">{l.language} · {l.count}</Badge>)}
          </div>
        </Card>
      </div>
    </div>
  );
}
