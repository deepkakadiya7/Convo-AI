import clsx from "clsx";
import {
  BarChart3, Bell, BookOpen, ChevronDown, ExternalLink, Headphones, History, KeyRound, LayoutDashboard, LogOut, Menu,
  MonitorPlay, PhoneIncoming, Settings, Users, X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { api, type AgentStatus, type Role } from "../lib/api";
import { ROLE_LABEL, useAuth } from "../lib/auth";
import { ToneIcon, useEvents } from "../lib/events";
import { fmtDate } from "../lib/format";

const NAV: { to: string; label: string; icon: typeof LayoutDashboard; roles: Role[] }[] = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, roles: ["admin", "supervisor", "agent"] },
  { to: "/console", label: "Agent console", icon: Headphones, roles: ["admin", "supervisor", "agent"] },
  { to: "/floor", label: "Live floor", icon: MonitorPlay, roles: ["admin", "supervisor"] },
  { to: "/calls", label: "Calls", icon: History, roles: ["admin", "supervisor", "agent"] },
  { to: "/callbacks", label: "Callbacks", icon: PhoneIncoming, roles: ["admin", "supervisor", "agent"] },
  { to: "/analytics", label: "QA & analytics", icon: BarChart3, roles: ["admin", "supervisor"] },
  { to: "/knowledge", label: "Knowledge base", icon: BookOpen, roles: ["admin", "supervisor", "agent"] },
  { to: "/team", label: "Team", icon: Users, roles: ["admin", "supervisor"] },
  { to: "/settings", label: "Settings", icon: Settings, roles: ["admin", "supervisor", "agent"] },
];

export const STATUS_META: Record<AgentStatus, { label: string; dot: string }> = {
  available: { label: "Available", dot: "bg-emerald-500" },
  on_call: { label: "On a call", dot: "bg-rose-500" },
  wrap_up: { label: "Wrap-up", dot: "bg-amber-500" },
  break: { label: "On break", dot: "bg-sky-500" },
  offline: { label: "Offline", dot: "bg-slate-400" },
};

export function Logo({ light = false, compact = false }: { light?: boolean; compact?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <svg viewBox="0 0 32 32" className="h-8 w-8 shrink-0">
        <defs><linearGradient id="vdg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#6366f1" /><stop offset="1" stopColor="#8b5cf6" /></linearGradient></defs>
        <rect width="32" height="32" rx="9" fill="url(#vdg)" />
        <path d="M7 16h3l2-6 4 12 3-9 2 3h4" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className={clsx("text-base font-semibold tracking-tight", light ? "text-white" : "text-slate-900")}>VaaniDesk</div>
          <div className={clsx("text-[11px]", light ? "text-slate-400" : "text-slate-500")}>Real-time AI call support</div>
        </div>
      )}
    </div>
  );
}

export function Avatar({ name, className }: { name: string; className?: string }) {
  const initials = name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  const hue = [...name].reduce((h, c) => h + c.charCodeAt(0), 0) % 360;
  return <span className={clsx("inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold text-white", className)} style={{ background: `hsl(${hue} 55% 50%)` }}>{initials}</span>;
}

function useClickAway(onAway: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onAway(); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [onAway]);
  return ref;
}

function StatusPicker() {
  const { user, setUser } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useClickAway(() => setOpen(false));
  if (!user) return null;
  const meta = STATUS_META[user.status];
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">
        <span className={clsx("h-2 w-2 rounded-full", meta.dot)} /> {meta.label} <ChevronDown className="h-3 w-3" />
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-1 w-44 rounded-xl border border-slate-200 bg-white p-1 shadow-lg">
          {(["available", "break", "wrap_up", "offline"] as AgentStatus[]).map((s) => (
            <button key={s} disabled={user.status === "on_call"} onClick={async () => { setUser(await api.setStatus(s)); setOpen(false); }}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-50 disabled:opacity-50">
              <span className={clsx("h-2 w-2 rounded-full", STATUS_META[s].dot)} /> {STATUS_META[s].label}
            </button>
          ))}
          {user.status === "on_call" && <p className="px-3 pb-2 text-[11px] text-slate-400">Status updates automatically during calls.</p>}
        </div>
      )}
    </div>
  );
}

function Notifications() {
  const { notices, unread, markRead, status } = useEvents();
  const [open, setOpen] = useState(false);
  const ref = useClickAway(() => setOpen(false));
  const navigate = useNavigate();
  return (
    <div ref={ref} className="relative">
      <button aria-label="Notifications" onClick={() => { setOpen(!open); markRead(); }} className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100">
        <Bell className="h-5 w-5" />
        {unread > 0 && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">{unread}</span>}
        <span className={clsx("absolute bottom-1 right-1 h-1.5 w-1.5 rounded-full", status === "open" ? "bg-emerald-500" : "bg-amber-400")} title={status === "open" ? "Real-time connected" : "Reconnecting"} />
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-1 w-80 rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="border-b border-slate-100 px-4 py-2 text-sm font-semibold">Notifications</div>
          <div className="max-h-96 overflow-y-auto p-1">
            {notices.length === 0 ? <p className="p-4 text-center text-xs text-slate-400">Escalation alerts, callbacks and coaching notes appear here in real time.</p> : notices.map((n) => (
              <button key={n.id} onClick={() => { if (n.href) navigate(n.href); setOpen(false); }} className="flex w-full gap-2 rounded-lg p-2 text-left hover:bg-slate-50">
                <ToneIcon tone={n.tone} />
                <span className="min-w-0">
                  <span className="block text-xs font-semibold text-slate-800">{n.title}</span>
                  {n.body && <span className="block truncate text-xs text-slate-500">{n.body}</span>}
                  <span className="text-[10px] text-slate-400">{fmtDate(n.at.toISOString())}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function UserMenu() {
  const { user, org, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useClickAway(() => setOpen(false));
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} className="flex items-center gap-2 rounded-lg p-1 hover:bg-slate-100">
        <Avatar name={user.name} />
        <span className="hidden text-left leading-tight md:block">
          <span className="block text-sm font-medium text-slate-800">{user.name}</span>
          <span className="block text-[11px] text-slate-500">{ROLE_LABEL[user.role]} · {org?.name}</span>
        </span>
        <ChevronDown className="hidden h-4 w-4 text-slate-400 md:block" />
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-1 w-56 rounded-xl border border-slate-200 bg-white p-1 shadow-lg">
          <div className="px-3 py-2 text-xs text-slate-500">{user.email}</div>
          <button onClick={() => { navigate("/settings"); setOpen(false); }} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-slate-50"><KeyRound className="h-4 w-4" /> Profile & password</button>
          {org && <a href={`/support/${org.slug}`} target="_blank" rel="noreferrer" className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-slate-50"><ExternalLink className="h-4 w-4" /> Customer support page</a>}
          <button onClick={() => { signOut(); navigate("/login"); }} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-rose-600 hover:bg-rose-50"><LogOut className="h-4 w-4" /> Sign out</button>
        </div>
      )}
    </div>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  const { user, org } = useAuth();
  const [open, setOpen] = useState(false);
  if (!user) return null;
  const items = NAV.filter((n) => n.roles.includes(user.role));
  const nav = (
    <nav className="flex flex-col gap-0.5">
      {items.map(({ to, label, icon: Icon }) => (
        <NavLink key={to} to={to} onClick={() => setOpen(false)}
          className={({ isActive }) => clsx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
            isActive ? "bg-white/10 text-white shadow-inner" : "text-slate-400 hover:bg-white/5 hover:text-white")}>
          <Icon className="h-4 w-4" /> {label}
        </NavLink>
      ))}
    </nav>
  );
  return (
    <div className="flex min-h-full">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col bg-slate-950 p-4 lg:flex">
        <Link to="/dashboard"><Logo light /></Link>
        <div className="mt-6 rounded-lg bg-white/5 px-3 py-2">
          <div className="truncate text-sm font-medium text-white">{org?.name}</div>
          <div className="text-[11px] text-slate-400">{org?.is_demo ? "Demo workspace" : "Workspace"} · {ROLE_LABEL[user.role]}</div>
        </div>
        <div className="mt-4 flex-1 overflow-y-auto">{nav}</div>
        {org?.is_demo && <p className="text-[11px] leading-relaxed text-slate-500">VaaniTel is a fictional telecom. Its calls are generated, then scored by the same live AI pipeline your own calls go through.</p>}
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/85 px-4 py-2 backdrop-blur md:px-6">
          <div className="flex items-center gap-2 lg:hidden">
            <button onClick={() => setOpen(!open)} aria-label="Menu" className="rounded-lg p-2 hover:bg-slate-100">{open ? <X /> : <Menu />}</button>
            <Logo compact />
          </div>
          <div className="hidden text-xs text-slate-500 lg:block">{org?.is_demo && <span className="rounded-full bg-amber-50 px-2 py-1 font-medium text-amber-700 ring-1 ring-amber-200">Demo data · changes are shared with other visitors</span>}</div>
          <div className="flex items-center gap-2">
            <StatusPicker />
            <Notifications />
            <UserMenu />
          </div>
        </header>
        {open && <div className="bg-slate-950 p-4 lg:hidden">{nav}</div>}
        <main className="mx-auto w-full max-w-[1400px] flex-1 p-4 md:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
