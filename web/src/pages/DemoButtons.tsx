import clsx from "clsx";
import { Headphones, MonitorPlay, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Role } from "../lib/api";
import { useAuth } from "../lib/auth";

const ROLES: { role: Role; title: string; who: string; icon: typeof Headphones; blurb: string }[] = [
  { role: "agent", title: "Agent", who: "Priya Sharma", icon: Headphones, blurb: "Take calls with live captions, AI coaching and a running QA score." },
  { role: "supervisor", title: "Supervisor", who: "Rohit Kapoor", icon: MonitorPlay, blurb: "Watch the live floor, get escalation alerts, whisper to agents." },
  { role: "admin", title: "Admin", who: "Aarti Desai", icon: ShieldCheck, blurb: "Manage users and roles, API keys, webhooks and the audit log." },
];

export default function DemoButtons({ dark = false }: { dark?: boolean }) {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState<Role | null>(null);
  const [error, setError] = useState<string | null>(null);

  const go = async (role: Role) => {
    setBusy(role);
    setError(null);
    try {
      signIn(await api.demo(role));
      navigate(role === "agent" ? "/console" : role === "supervisor" ? "/floor" : "/dashboard");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg.includes("fetch") ? "The server is waking up (free hosting sleeps when idle). Try again in ~30 seconds." : msg);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <div className="grid gap-3 sm:grid-cols-3">
        {ROLES.map(({ role, title, who, icon: Icon, blurb }) => (
          <button key={role} onClick={() => go(role)} disabled={!!busy}
            className={clsx("group rounded-xl border p-4 text-left transition disabled:opacity-60",
              dark ? "border-white/10 bg-white/5 hover:border-indigo-400/60 hover:bg-white/10" : "border-slate-200 bg-white hover:border-brand-300 hover:shadow-md")}>
            <div className="flex items-center gap-2">
              <span className={clsx("rounded-lg p-1.5", dark ? "bg-indigo-500/20 text-indigo-300" : "bg-brand-50 text-brand-600")}><Icon className="h-4 w-4" /></span>
              <span className={clsx("text-sm font-semibold", dark ? "text-white" : "text-slate-900")}>{busy === role ? "Signing in..." : `Try as ${title}`}</span>
            </div>
            <p className={clsx("mt-2 text-xs", dark ? "text-slate-400" : "text-slate-500")}>{blurb}</p>
            <p className={clsx("mt-2 text-[11px]", dark ? "text-slate-500" : "text-slate-400")}>{who}</p>
          </button>
        ))}
      </div>
      {error && <p className="mt-3 text-sm text-rose-400">{error}</p>}
    </div>
  );
}
