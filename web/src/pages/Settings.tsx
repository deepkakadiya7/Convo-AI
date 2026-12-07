import clsx from "clsx";
import { Building2, Code2, Copy, History, KeyRound, Plus, ShieldCheck, Trash2, UserRound, Webhook } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, inputClass } from "../components/ui";
import { API_BASE, api } from "../lib/api";
import { ROLE_LABEL, useAuth } from "../lib/auth";
import { fmtDate } from "../lib/format";
import { useAsync } from "../lib/hooks";

type Tab = "profile" | "workspace" | "developers" | "audit";

export default function SettingsPage() {
  const { can } = useAuth();
  const admin = can("admin");
  const tabs: { key: Tab; label: string; icon: typeof UserRound; show: boolean }[] = [
    { key: "profile", label: "Profile", icon: UserRound, show: true },
    { key: "workspace", label: "Workspace", icon: Building2, show: can("admin", "supervisor") },
    { key: "developers", label: "API & webhooks", icon: Code2, show: admin },
    { key: "audit", label: "Audit log", icon: History, show: admin },
  ];
  const [tab, setTab] = useState<Tab>("profile");
  return (
    <div>
      <PageHeader title="Settings" subtitle="Your profile, workspace configuration and integrations." />
      <div className="grid gap-6 lg:grid-cols-5">
        <nav className="flex gap-1 overflow-x-auto lg:flex-col">
          {tabs.filter((t) => t.show).map(({ key, label, icon: Icon }) => (
            <button key={key} onClick={() => setTab(key)} className={clsx("flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm font-medium", tab === key ? "bg-white text-slate-900 shadow-sm ring-1 ring-slate-200" : "text-slate-500 hover:bg-white/60")}>
              <Icon className="h-4 w-4" /> {label}
            </button>
          ))}
        </nav>
        <div className="space-y-6 lg:col-span-4">
          {tab === "profile" && <Profile />}
          {tab === "workspace" && <Workspace readOnly={!admin} />}
          {tab === "developers" && <Developers />}
          {tab === "audit" && <Audit />}
        </div>
      </div>
    </div>
  );
}

function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return <label className="grid gap-1 text-sm"><span className="font-medium text-slate-700">{label}</span>{children}{hint && <span className="text-xs text-slate-400">{hint}</span>}</label>;
}

function Profile() {
  const { user, org, setUser } = useAuth();
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  if (!user) return null;
  const change = async () => {
    try {
      await api.changePassword(cur, next);
      setMsg({ ok: true, text: "Password updated." });
      setUser({ ...user, must_change_password: false });
      setCur(""); setNext("");
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  };
  return (
    <>
      <Card title="Your profile">
        <dl className="grid gap-4 text-sm sm:grid-cols-2">
          <div><dt className="text-slate-500">Name</dt><dd className="font-medium">{user.name}</dd></div>
          <div><dt className="text-slate-500">Email</dt><dd className="font-medium">{user.email}</dd></div>
          <div><dt className="text-slate-500">Role</dt><dd><Badge tone="brand">{ROLE_LABEL[user.role]}</Badge></dd></div>
          <div><dt className="text-slate-500">Workspace</dt><dd className="font-medium">{org?.name}</dd></div>
          <div><dt className="text-slate-500">Team</dt><dd>{user.team}</dd></div>
          <div><dt className="text-slate-500">Languages</dt><dd>{user.languages.join(", ")}</dd></div>
        </dl>
      </Card>
      <Card title={<span className="flex items-center gap-2"><KeyRound className="h-4 w-4" /> Change password</span>}>
        {user.is_seed ? <p className="text-sm text-slate-500">Demo accounts keep their published password so every visitor can use them. Create your own workspace to manage real credentials.</p> : (
          <div className="grid max-w-md gap-3">
            {user.must_change_password && <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-800">You're using a temporary password. Please choose a new one.</p>}
            <Field label="Current password"><input type="password" className={inputClass} value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" /></Field>
            <Field label="New password" hint="At least 8 characters with an uppercase letter and a number."><input type="password" className={inputClass} value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></Field>
            {msg && <p className={clsx("text-sm", msg.ok ? "text-emerald-600" : "text-rose-600")}>{msg.text}</p>}
            <div><Button onClick={change} disabled={!cur || next.length < 8}>Update password</Button></div>
          </div>
        )}
      </Card>
    </>
  );
}

function Workspace({ readOnly }: { readOnly: boolean }) {
  const { setOrg } = useAuth();
  const current = useAsync(() => api.settings(), []);
  const [form, setForm] = useState({ name: "", escalation_threshold: 70, assistant_name: "", assistant_greeting: "", dispositions: "" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => {
    const o = current.data;
    if (o) setForm({ name: o.name, escalation_threshold: o.settings.escalation_threshold, assistant_name: o.settings.assistant_name, assistant_greeting: o.settings.assistant_greeting, dispositions: o.settings.dispositions.join("\n") });
  }, [current.data]);
  if (current.error) return <ErrorNote error={current.error} />;
  const save = async () => {
    try {
      const o = await api.updateSettings({ ...form, dispositions: form.dispositions.split("\n").map((d) => d.trim()).filter(Boolean) });
      setOrg(o);
      setMsg({ ok: true, text: "Saved. New calls use these settings right away." });
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  };
  const supportUrl = current.data ? `${location.origin}/support/${current.data.slug}` : "";
  return (
    <>
      <Card title="Workspace">
        <fieldset disabled={readOnly} className="grid gap-4">
          <Field label="Company name"><input className={inputClass} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label={`Escalation alert threshold: ${form.escalation_threshold}`} hint="Supervisors get an alert when a live call's escalation risk crosses this value.">
            <input type="range" min={30} max={95} value={form.escalation_threshold} onChange={(e) => setForm({ ...form, escalation_threshold: Number(e.target.value) })} />
          </Field>
          <Field label="Call dispositions" hint="One per line. Agents pick one at wrap-up.">
            <textarea className={clsx(inputClass, "h-28")} value={form.dispositions} onChange={(e) => setForm({ ...form, dispositions: e.target.value })} />
          </Field>
        </fieldset>
      </Card>
      <Card title="Customer support page">
        <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-slate-500">Public link:</span>
          <a href={supportUrl} target="_blank" rel="noreferrer" className="font-mono text-brand-600">{supportUrl}</a>
          <Button variant="ghost" className="px-2 py-1" onClick={() => navigator.clipboard.writeText(supportUrl)}><Copy className="h-3.5 w-3.5" /></Button>
        </div>
        <fieldset disabled={readOnly} className="grid gap-4">
          <Field label="Assistant name"><input className={inputClass} value={form.assistant_name} onChange={(e) => setForm({ ...form, assistant_name: e.target.value })} /></Field>
          <Field label="Greeting" hint="{assistant} and {company} are replaced automatically."><textarea className={clsx(inputClass, "h-20")} value={form.assistant_greeting} onChange={(e) => setForm({ ...form, assistant_greeting: e.target.value })} /></Field>
        </fieldset>
      </Card>
      {readOnly ? <p className="text-xs text-slate-500">Only admins can change workspace settings.</p> : (
        <div className="flex items-center gap-3"><Button onClick={save}>Save changes</Button>{msg && <span className={clsx("text-sm", msg.ok ? "text-emerald-600" : "text-rose-600")}>{msg.text}</span>}</div>
      )}
    </>
  );
}

function Developers() {
  const { org, setOrg } = useAuth();
  const keys = useAsync(() => api.apiKeys(), []);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<string | null>(null);
  const [hook, setHook] = useState({ url: org?.settings.webhook_url ?? "", secret: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const base = API_BASE || location.origin;

  const create = async () => {
    try {
      const k = await api.createApiKey(name || "Integration");
      setCreated(k.key);
      setName("");
      await keys.reload();
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  const revoke = async (id: string) => {
    if (!confirm("Revoke this key? Integrations using it stop working immediately.")) return;
    await api.revokeApiKey(id);
    await keys.reload();
  };
  const saveHook = async () => {
    try {
      const o = await api.updateSettings({ webhook_url: hook.url.trim(), ...(hook.secret ? { webhook_secret: hook.secret } : {}) });
      setOrg(o);
      setHook({ ...hook, secret: "" });
      setMsg("Webhook saved.");
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };

  return (
    <>
      {err && <ErrorNote error={err} />}
      <Card title={<span className="flex items-center gap-2"><KeyRound className="h-4 w-4" /> API keys</span>}>
        <p className="mb-4 text-sm text-slate-500">Let your dialer or CCaaS platform stream calls into VaaniDesk. Keys are stored hashed; you see the full key once.</p>
        {created && (
          <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm">
            <div className="font-medium text-emerald-900">Copy your new key now. It won't be shown again.</div>
            <div className="mt-2 flex items-center gap-2"><code className="break-all rounded bg-white px-2 py-1 font-mono text-xs">{created}</code><Button variant="secondary" className="px-2 py-1" onClick={() => navigator.clipboard.writeText(created)}><Copy className="h-3.5 w-3.5" /></Button></div>
          </div>
        )}
        <div className="mb-4 flex gap-2"><input className={inputClass} placeholder="Key name, e.g. Exotel production" value={name} onChange={(e) => setName(e.target.value)} /><Button onClick={create}><Plus className="h-4 w-4" /> Create key</Button></div>
        {!keys.data?.length ? <Empty>No API keys yet.</Empty> : (
          <ul className="divide-y divide-slate-100 text-sm">
            {keys.data.map((k) => (
              <li key={k.id} className={clsx("flex items-center justify-between py-2", k.revoked && "opacity-50")}>
                <span><span className="font-medium">{k.name}</span> <code className="ml-2 text-xs text-slate-500">{k.prefix}…</code></span>
                <span className="flex items-center gap-3 text-xs text-slate-500">
                  {k.revoked ? <Badge tone="rose">revoked</Badge> : <>last used {k.last_used_at ? fmtDate(k.last_used_at) : "never"}<Button variant="ghost" className="px-2 py-1" onClick={() => revoke(k.id)}><Trash2 className="h-3.5 w-3.5 text-rose-500" /></Button></>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title={<span className="flex items-center gap-2"><Webhook className="h-4 w-4" /> Webhook</span>}>
        <p className="mb-4 text-sm text-slate-500">We POST <code>call.completed</code> with the summary, QA score and disposition to this URL, signed with <code>X-VaaniDesk-Signature: sha256=HMAC(secret, body)</code>.</p>
        <div className="grid gap-3">
          <Field label="Endpoint URL (https)"><input className={inputClass} placeholder="https://crm.example.com/hooks/vaanidesk" value={hook.url} onChange={(e) => setHook({ ...hook, url: e.target.value })} /></Field>
          <Field label="Signing secret" hint={org?.settings.webhook_secret_set ? "A secret is set. Enter a new one to rotate it." : "Optional but recommended."}><input className={inputClass} type="password" value={hook.secret} onChange={(e) => setHook({ ...hook, secret: e.target.value })} autoComplete="off" /></Field>
          <div className="flex items-center gap-3"><Button onClick={saveHook}>Save webhook</Button>{msg && <span className="text-sm text-emerald-600">{msg}</span>}</div>
        </div>
      </Card>
      <Card title={<span className="flex items-center gap-2"><Code2 className="h-4 w-4" /> Quick start</span>}>
        <pre className="overflow-x-auto rounded-lg bg-slate-950 p-4 text-xs leading-relaxed text-slate-300">{`# 1. start a call (agent_email is optional)
curl -X POST ${base}/api/v1/calls -H "X-API-Key: $KEY" -H "Content-Type: application/json" \\
  -d '{"agent_email":"agent@yourco.com","customer_name":"Ankit","language":"hi-IN"}'

# 2. stream transcript segments as they arrive -> live insights back
curl -X POST ${base}/api/v1/calls/$CALL_ID/segments -H "X-API-Key: $KEY" -H "Content-Type: application/json" \\
  -d '{"segments":[{"speaker":"customer","text":"My refund has not come yet"}]}'

# 3. end the call -> full QA scorecard, summary, webhook
curl -X POST ${base}/api/v1/calls/$CALL_ID/end -H "X-API-Key: $KEY"`}</pre>
        <a href={`${base}/docs`} target="_blank" rel="noreferrer" className="mt-3 inline-block text-sm font-medium text-brand-600">Full OpenAPI reference →</a>
      </Card>
    </>
  );
}

function Audit() {
  const log = useAsync(() => api.audit(), []);
  return (
    <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" /> Audit log</span>} bodyClass="p-0">
      {log.error ? <div className="p-4"><ErrorNote error={log.error} /></div> : !log.data?.length ? <div className="p-4"><Empty>No activity yet.</Empty></div> : (
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-2">When</th><th className="px-4 py-2">Who</th><th className="px-4 py-2">Action</th><th className="px-4 py-2">Detail</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {log.data.map((r) => (
              <tr key={r.id}><td className="whitespace-nowrap px-4 py-2 text-xs text-slate-500">{fmtDate(r.at)}</td><td className="px-4 py-2 text-xs">{r.user ?? "system"}</td><td className="px-4 py-2"><code className="text-xs">{r.action}</code></td><td className="px-4 py-2 text-xs text-slate-600">{r.detail}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
