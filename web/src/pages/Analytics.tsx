import clsx from "clsx";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, ErrorNote, PageHeader, QaScore, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { fmtDuration } from "../lib/format";
import { useAsync } from "../lib/hooks";

const passColor = (rate: number) => (rate >= 80 ? "#10b981" : rate >= 60 ? "#f59e0b" : "#f43f5e");

export default function Analytics() {
  const board = useAsync(() => api.agentsBoard(), []);
  const qa = useAsync(() => api.qa(), []);
  if (board.error || qa.error) return <ErrorNote error={(board.error || qa.error)!} onRetry={() => { void board.reload(); void qa.reload(); }} />;
  if (!board.data || !qa.data) return <Spinner label="Crunching scorecards..." />;

  return (
    <div className="space-y-6">
      <PageHeader title="QA & agent analytics" subtitle="Automatic QA on 100% of calls, instead of the 2% a human team can sample. Coaching focus is each agent's weakest criteria." />

      <Card title="Agent leaderboard" bodyClass="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-2">#</th><th className="px-4 py-2">Agent</th><th className="px-4 py-2">Calls</th><th className="px-4 py-2">Avg QA</th><th className="px-4 py-2">CSAT</th><th className="px-4 py-2">Resolved</th><th className="px-4 py-2">Escalated</th><th className="px-4 py-2">AHT</th><th className="px-4 py-2">Coaching focus</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {board.data.map((r, i) => (
                <tr key={r.agent.id}>
                  <td className="px-4 py-2 text-slate-400">{i + 1}</td>
                  <td className="px-4 py-2"><div className="font-medium text-slate-800">{r.agent.name}</div><div className="text-xs text-slate-400">{r.agent.team}</div></td>
                  <td className="px-4 py-2 tabular-nums">{r.calls}</td>
                  <td className="px-4 py-2"><QaScore score={r.avg_qa} /></td>
                  <td className="px-4 py-2 tabular-nums">{r.avg_csat ?? "-"}</td>
                  <td className="px-4 py-2 tabular-nums">{r.resolution_rate}%</td>
                  <td className={clsx("px-4 py-2 tabular-nums", r.escalation_rate > 10 && "text-rose-600")}>{r.escalation_rate}%</td>
                  <td className="px-4 py-2 tabular-nums">{fmtDuration(r.avg_handle_time_sec)}</td>
                  <td className="px-4 py-2"><div className="flex flex-wrap gap-1">{r.coaching_focus.map((f) => <Badge key={f.criterion} tone={f.avg < 50 ? "rose" : "amber"}>{f.criterion} · {f.avg}</Badge>)}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Criterion pass rate (lowest first)">
          <div className="h-[460px]">
            <ResponsiveContainer>
              <BarChart data={qa.data.criteria} layout="vertical" margin={{ left: 50 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748b" }} unit="%" />
                <YAxis type="category" dataKey="name" width={170} tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip formatter={(v) => [`${v}%`, "Pass rate"]} />
                <Bar dataKey="pass_rate" radius={[0, 4, 4, 0]}>{qa.data.criteria.map((c) => <Cell key={c.key} fill={passColor(c.pass_rate)} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <div className="space-y-6">
          <Card title="QA score distribution">
            <div className="h-52">
              <ResponsiveContainer>
                <BarChart data={qa.data.distribution}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="range" tick={{ fontSize: 10, fill: "#64748b" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} width={30} />
                  <Tooltip />
                  <Bar dataKey="count" name="Calls" fill="#6366f1" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card title="Section averages">
            <ul className="space-y-3">
              {qa.data.sections.map((s) => (
                <li key={s.key}>
                  <div className="mb-1 flex justify-between text-sm"><span className="text-slate-700">{s.name}</span><QaScore score={s.avg} /></div>
                  <div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-brand-500" style={{ width: `${s.avg ?? 0}%` }} /></div>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Top escalation drivers">
            <ul className="space-y-1 text-sm">
              {qa.data.escalation_reasons.length === 0 ? <li className="text-slate-400">No escalations.</li> : qa.data.escalation_reasons.map((r) => (
                <li key={r.reason} className="flex justify-between"><span className="text-slate-600">{r.reason}</span><span className="tabular-nums font-medium">{r.count}</span></li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
