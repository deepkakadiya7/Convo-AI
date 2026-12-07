import clsx from "clsx";
import { Copy, KeyRound, Plus, ShieldCheck, UserX } from "lucide-react";
import { useState } from "react";
import { Avatar, STATUS_META } from "../components/Layout";
import { Badge, Button, Card, ErrorNote, PageHeader, Spinner, inputClass } from "../components/ui";
import { api, type Role, type User } from "../lib/api";
import { ROLE_LABEL, useAuth } from "../lib/auth";
import { useEvent } from "../lib/events";
import { LANGUAGES, fmtDate } from "../lib/format";
import { useAsync } from "../lib/hooks";

export default function Team() {
  const { user: me, can } = useAuth();
  const admin = can("admin");
  const users = useAsync(() => api.users(), []);
  const roles = useAsync(() => api.roles(), []);
  const [inviting, setInviting] = useState(false);
  const [form, setForm] = useState({ name: "", email: "", role: "agent" as Role, team: "General", languages: ["en-IN"] });
  const [secret, setSecret] = useState<{ email: string; password: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEvent((msg) => {
    if (msg.type === "agent_status") users.setData((l) => (l ?? []).map((u) => (u.id === msg.user.id ? { ...u, status: msg.user.status } : u)));
  });

  const run = async (fn: () => Promise<void>) => {
    setErr(null);
    try { await fn(); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  const invite = () => run(async () => {
    const r = await api.createUser(form);
    users.setData((l) => [...(l ?? []), r.user]);
    setSecret({ email: r.user.email, password: r.temporary_password });
    setInviting(false);
    setForm({ ...form, name: "", email: "" });
  });
  const patchUser = (u: User, body: Partial<User>) => run(async () => {
    const updated = await api.updateUser(u.id, body);
    users.setData((l) => (l ?? []).map((x) => (x.id === u.id ? updated : x)));
  });
  const reset = (u: User) => run(async () => {
    const r = await api.resetPassword(u.id);
    setSecret({ email: u.email, password: r.temporary_password });
  });

  const byRole = (r: Role) => (users.data ?? []).filter((u) => u.role === r).length;

  return (
    <div>
      <PageHeader title="Team" subtitle={admin ? "Invite people, assign roles and deactivate access. Every change is written to the audit log." : "Your workspace's people and their live status. Only admins can change roles."}
        actions={admin && <Button onClick={() => setInviting(!inviting)}><Plus className="h-4 w-4" /> Add user</Button>} />
      {err && <div className="mb-4"><ErrorNote error={err} /></div>}
      {secret && (
        <div className="mb-6 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <div className="font-semibold">Share these sign-in details with {secret.email}</div>
          <div className="mt-2 flex flex-wrap items-center gap-2">Temporary password: <code className="rounded bg-white px-2 py-1 font-mono">{secret.password}</code>
            <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => navigator.clipboard.writeText(secret.password)}><Copy className="h-3 w-3" /> Copy</Button></div>
          <p className="mt-2 text-xs text-emerald-700">Shown once. They'll be asked to choose a new password after signing in.</p>
          <button className="mt-2 text-xs underline" onClick={() => setSecret(null)}>Dismiss</button>
        </div>
      )}
      {inviting && (
        <Card title="Add a user" className="mb-6">
          <div className="grid gap-3 md:grid-cols-5">
            <input className={inputClass} placeholder="Full name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input className={inputClass} placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <select className={inputClass} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
              {(["agent", "supervisor", "admin"] as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
            </select>
            <input className={inputClass} placeholder="Team (e.g. Billing)" value={form.team} onChange={(e) => setForm({ ...form, team: e.target.value })} />
            <Button onClick={invite} disabled={form.name.length < 2 || !form.email.includes("@")}>Create user</Button>
          </div>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            {LANGUAGES.slice(0, 8).map((l) => (
              <label key={l.code} className={clsx("cursor-pointer rounded-full px-2 py-1 ring-1", form.languages.includes(l.code) ? "bg-brand-50 text-brand-700 ring-brand-200" : "text-slate-500 ring-slate-200")}>
                <input type="checkbox" className="hidden" checked={form.languages.includes(l.code)} onChange={(e) => setForm({ ...form, languages: e.target.checked ? [...form.languages, l.code] : form.languages.filter((x) => x !== l.code) })} />{l.label}
              </label>
            ))}
          </div>
        </Card>
      )}

      <div className="grid gap-6 xl:grid-cols-4">
        <div className="xl:col-span-3">
          {users.loading ? <Spinner /> : users.error ? <ErrorNote error={users.error} onRetry={users.reload} /> : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr><th className="px-4 py-2">Person</th><th className="px-4 py-2">Role</th><th className="px-4 py-2">Team</th><th className="px-4 py-2">Status</th><th className="px-4 py-2">Last sign-in</th>{admin && <th className="px-4 py-2 text-right">Actions</th>}</tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(users.data ?? []).map((u) => (
                    <tr key={u.id} className={clsx(!u.active && "opacity-50")}>
                      <td className="px-4 py-3"><div className="flex items-center gap-3"><Avatar name={u.name} /><div><div className="font-medium text-slate-800">{u.name} {u.id === me?.id && <span className="text-xs text-slate-400">(you)</span>}</div><div className="text-xs text-slate-500">{u.email}</div></div></div></td>
                      <td className="px-4 py-3">
                        {admin && u.id !== me?.id && !u.is_seed ? (
                          <select className="rounded-md border border-slate-200 px-2 py-1 text-xs" value={u.role} onChange={(e) => patchUser(u, { role: e.target.value as Role })}>
                            {(["agent", "supervisor", "admin"] as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
                          </select>
                        ) : <Badge tone={u.role === "admin" ? "brand" : u.role === "supervisor" ? "sky" : "slate"}>{ROLE_LABEL[u.role]}</Badge>}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">{u.team}<div className="text-slate-400">{u.languages.join(", ")}</div></td>
                      <td className="px-4 py-3 text-xs">{u.active ? <span className="flex items-center gap-1.5"><span className={clsx("h-2 w-2 rounded-full", STATUS_META[u.status].dot)} />{STATUS_META[u.status].label}</span> : <Badge tone="rose">deactivated</Badge>}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{u.last_login_at ? fmtDate(u.last_login_at) : "never"}</td>
                      {admin && (
                        <td className="px-4 py-3 text-right">
                          {u.is_seed ? <span className="text-[11px] text-slate-400">demo account</span> : u.id !== me?.id && (
                            <span className="inline-flex gap-1">
                              <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => reset(u)} title="Reset password"><KeyRound className="h-3.5 w-3.5" /></Button>
                              <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => patchUser(u, { active: !u.active })} title={u.active ? "Deactivate" : "Reactivate"}>{u.active ? <UserX className="h-3.5 w-3.5 text-rose-500" /> : "Reactivate"}</Button>
                            </span>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-600" /> Roles & access</span>}>
          <div className="space-y-4">
            {(["admin", "supervisor", "agent"] as Role[]).map((r) => (
              <div key={r}>
                <div className="flex items-center justify-between text-sm font-semibold text-slate-800">{ROLE_LABEL[r]} <span className="text-xs font-normal text-slate-400">{byRole(r)} people</span></div>
                <ul className="mt-1 space-y-0.5 text-xs text-slate-500">{(roles.data?.permissions[r] ?? []).map((p) => <li key={p}>• {p}</li>)}</ul>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
