import clsx from "clsx";
import { PhoneCall, PhoneIncoming, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Spinner, inputClass } from "../components/ui";
import { api, type CallbackReq } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useEvent } from "../lib/events";
import { fmtDate } from "../lib/format";
import { useAsync } from "../lib/hooks";

const TABS = ["pending", "scheduled", "done"] as const;

export default function Callbacks() {
  const { can } = useAuth();
  const manager = can("admin", "supervisor");
  const [tab, setTab] = useState<(typeof TABS)[number]>("pending");
  const list = useAsync(() => api.callbacks(), []);
  const agents = useAsync(() => (manager ? api.agents() : Promise.resolve([])), [manager]);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({ name: "", phone: "", reason: "", assigned_to: "" });
  const [err, setErr] = useState<string | null>(null);

  useEvent((msg) => {
    if (msg.type === "callback_created" || msg.type === "callback_assigned") list.setData((c) => [msg.callback, ...(c ?? []).filter((x) => x.id !== msg.callback.id)]);
    if (msg.type === "callback_updated") list.setData((c) => (c ?? []).map((x) => (x.id === msg.callback.id ? msg.callback : x)));
  });

  const update = async (c: CallbackReq, body: { status?: string; assigned_to?: string }) => {
    try {
      const u = await api.updateCallback(c.id, body);
      list.setData((l) => (l ?? []).map((x) => (x.id === u.id ? u : x)));
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  const create = async () => {
    try {
      const c = await api.createCallback({ ...form, assigned_to: form.assigned_to || undefined });
      list.setData((l) => [c, ...(l ?? []).filter((x) => x.id !== c.id)]);
      setAdding(false);
      setForm({ name: "", phone: "", reason: "", assigned_to: "" });
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };

  const rows = (list.data ?? []).filter((c) => c.status === tab);
  const count = (s: string) => (list.data ?? []).filter((c) => c.status === s).length;

  return (
    <div>
      <PageHeader title="Callbacks" subtitle={manager ? "Customers waiting for a human: from the support bot, escalations and agent follow-ups. Assign them and track to done." : "Callbacks assigned to you."}
        actions={<Button onClick={() => setAdding(!adding)}><Plus className="h-4 w-4" /> New callback</Button>} />
      {err && <div className="mb-4"><ErrorNote error={err} /></div>}
      {adding && (
        <Card title="Schedule a callback" className="mb-6">
          <div className="grid gap-3 md:grid-cols-4">
            <input className={inputClass} placeholder="Customer name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input className={inputClass} placeholder="Phone" inputMode="tel" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            <input className={clsx(inputClass, "md:col-span-2")} placeholder="Reason" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
            {manager && (
              <select className={inputClass} value={form.assigned_to} onChange={(e) => setForm({ ...form, assigned_to: e.target.value })}>
                <option value="">Unassigned</option>
                {(agents.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
            )}
            <Button onClick={create} disabled={form.phone.replace(/\D/g, "").length < 6}>Save</Button>
          </div>
        </Card>
      )}
      <div className="mb-4 flex gap-1 rounded-lg bg-slate-100 p-1 text-sm font-medium sm:inline-flex">
        {TABS.map((t) => (
          <button key={t} onClick={() => setTab(t)} className={clsx("rounded-md px-4 py-1.5 capitalize", tab === t ? "bg-white text-slate-900 shadow" : "text-slate-500")}>{t} <span className="text-xs text-slate-400">{count(t)}</span></button>
        ))}
      </div>
      {list.loading ? <Spinner /> : list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : rows.length === 0 ? (
        <Card><Empty><PhoneIncoming className="mr-2 h-4 w-4" /> Nothing {tab}.</Empty></Card>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-2">Customer</th><th className="px-4 py-2">Reason</th><th className="px-4 py-2">Priority</th><th className="px-4 py-2">Assigned</th><th className="px-4 py-2">Created</th><th className="px-4 py-2 text-right">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((c) => (
                <tr key={c.id} className="align-top">
                  <td className="px-4 py-3"><div className="font-medium text-slate-800">{c.name}</div><div className="text-xs text-slate-500">{c.phone}</div></td>
                  <td className="max-w-md px-4 py-3 text-xs text-slate-600">{c.reason || "-"}{c.call_id && <Link to={`/calls/${c.call_id}`} className="ml-1 text-brand-600">view call</Link>}</td>
                  <td className="px-4 py-3">{c.priority === "high" ? <Badge tone="rose">high</Badge> : <Badge>normal</Badge>}</td>
                  <td className="px-4 py-3 text-xs">
                    {manager ? (
                      <select className="rounded-md border border-slate-200 px-2 py-1 text-xs" value={c.assigned_to ?? ""} onChange={(e) => update(c, { assigned_to: e.target.value })}>
                        <option value="">Unassigned</option>
                        {(agents.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                      </select>
                    ) : c.assignee ?? "-"}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">{fmtDate(c.created_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <span className="inline-flex gap-1">
                      {c.status === "pending" && <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => update(c, { status: "scheduled" })}>Schedule</Button>}
                      {c.status !== "done" && <Button className="px-2 py-1 text-xs" onClick={() => update(c, { status: "done" })}><PhoneCall className="h-3 w-3" /> Done</Button>}
                      {c.status === "done" && <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => update(c, { status: "pending" })}>Reopen</Button>}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
