import clsx from "clsx";
import { BarChart3, BookOpen, Headphones, History, LayoutDashboard, MessageCircle, MonitorPlay, Menu, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/console", label: "Agent Console", icon: Headphones },
  { to: "/monitor", label: "Live Monitor", icon: MonitorPlay },
  { to: "/calls", label: "Call History", icon: History },
  { to: "/analytics", label: "QA & Analytics", icon: BarChart3 },
  { to: "/knowledge", label: "Knowledge Base", icon: BookOpen },
];

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <svg viewBox="0 0 32 32" className="h-8 w-8"><rect width="32" height="32" rx="8" fill="#4f46e5" /><path d="M7 16h3l2-6 4 12 3-9 2 3h4" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
      <div className="leading-tight">
        <div className={clsx("text-base font-semibold", light ? "text-white" : "text-slate-900")}>VaaniDesk</div>
        <div className={clsx("text-[11px]", light ? "text-slate-400" : "text-slate-500")}>Real-time AI call support</div>
      </div>
    </div>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const nav = (
    <nav className="flex flex-col gap-1">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={() => setOpen(false)}
          className={({ isActive }) => clsx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
            isActive ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-white")}>
          <Icon className="h-4 w-4" /> {label}
        </NavLink>
      ))}
      <div className="my-3 border-t border-white/10" />
      <a href="/support" target="_blank" rel="noreferrer" className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-400 hover:bg-white/5 hover:text-white">
        <MessageCircle className="h-4 w-4" /> Customer self-service
      </a>
    </nav>
  );
  return (
    <div className="flex min-h-full">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col bg-slate-900 p-4 lg:flex">
        <Logo light />
        <div className="mt-8 flex-1">{nav}</div>
        <p className="text-[11px] leading-relaxed text-slate-500">Demo workspace for a fictional telecom, "VaaniTel". Data is generated and analysed by the live pipeline.</p>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
          <Logo />
          <button onClick={() => setOpen(!open)} aria-label="Menu" className="rounded-lg p-2 hover:bg-slate-100">{open ? <X /> : <Menu />}</button>
        </header>
        {open && <div className="bg-slate-900 p-4 lg:hidden">{nav}</div>}
        <main className="mx-auto w-full max-w-[1400px] flex-1 p-4 md:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
