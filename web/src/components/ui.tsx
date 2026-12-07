import clsx from "clsx";
import type { ReactNode } from "react";
import type { SentimentLabel } from "../lib/api";
import { riskColor, scoreColor } from "../lib/format";

export function Card({ title, action, children, className, bodyClass }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={clsx("rounded-xl border border-slate-200 bg-white shadow-sm", className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
          <h3 className="text-sm font-semibold text-slate-700">{title}</h3>
          {action}
        </header>
      )}
      <div className={clsx("p-4", bodyClass)}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Kpi({ label, value, hint, icon, tone = "slate" }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; tone?: "slate" | "green" | "amber" | "rose" | "brand" }) {
  const tones = {
    slate: "bg-slate-100 text-slate-600",
    green: "bg-emerald-50 text-emerald-600",
    amber: "bg-amber-50 text-amber-600",
    rose: "bg-rose-50 text-rose-600",
    brand: "bg-brand-50 text-brand-600",
  };
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</span>
        {icon && <span className={clsx("rounded-lg p-1.5", tones[tone])}>{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold text-slate-900">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function Badge({ children, tone = "slate", className }: { children: ReactNode; tone?: "slate" | "green" | "amber" | "rose" | "brand" | "sky"; className?: string }) {
  const tones = {
    slate: "bg-slate-100 text-slate-700",
    green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    amber: "bg-amber-50 text-amber-700 ring-amber-200",
    rose: "bg-rose-50 text-rose-700 ring-rose-200",
    brand: "bg-brand-50 text-brand-700 ring-brand-100",
    sky: "bg-sky-50 text-sky-700 ring-sky-200",
  };
  return <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ring-transparent", tones[tone], className)}>{children}</span>;
}

export function SentimentBadge({ label, value }: { label: SentimentLabel | null; value?: number | null }) {
  if (!label) return <Badge>-</Badge>;
  const tone = label === "positive" ? "green" : label === "negative" ? "rose" : "slate";
  return (
    <Badge tone={tone}>
      {label}
      {value != null && <span className="opacity-70">{value > 0 ? "+" : ""}{value.toFixed(2)}</span>}
    </Badge>
  );
}

export function QaScore({ score, grade, size = "md" }: { score: number | null; grade?: string | null; size?: "md" | "lg" }) {
  return (
    <span className={clsx("font-semibold tabular-nums", scoreColor(score), size === "lg" ? "text-3xl" : "text-sm")}>
      {score == null ? "-" : score.toFixed(0)}
      {grade && <span className={clsx("ml-1 font-medium opacity-70", size === "lg" ? "text-lg" : "text-xs")}>{grade}</span>}
    </span>
  );
}

export function RiskBar({ value, showLabel = true }: { value: number; showLabel?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-full min-w-16 overflow-hidden rounded-full bg-slate-100">
        <div className={clsx("h-full rounded-full transition-all duration-500", riskColor(value))} style={{ width: `${Math.max(3, value)}%` }} />
      </div>
      {showLabel && <span className="w-8 text-right text-xs tabular-nums text-slate-600">{value}</span>}
    </div>
  );
}

export function Gauge({ value, label, sub }: { value: number; label: string; sub?: string }) {
  // value in [0, 100]
  const angle = (Math.min(100, Math.max(0, value)) / 100) * 180;
  const color = value >= 70 ? "#f43f5e" : value >= 45 ? "#f59e0b" : "#10b981";
  const r = 46;
  const rad = (Math.PI * (180 - angle)) / 180;
  const x = 60 + r * Math.cos(rad);
  const y = 60 - r * Math.sin(rad);
  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 120 68" className="w-36">
        <path d="M14 60 A46 46 0 0 1 106 60" fill="none" stroke="#e2e8f0" strokeWidth="10" strokeLinecap="round" />
        {value > 0 && <path d={`M14 60 A46 46 0 0 1 ${x.toFixed(2)} ${y.toFixed(2)}`} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round" style={{ transition: "all .5s" }} />}
        <text x="60" y="58" textAnchor="middle" className="fill-slate-800" style={{ fontSize: 20, fontWeight: 600 }}>{value}</text>
      </svg>
      <span className="text-xs font-medium text-slate-600">{label}</span>
      {sub && <span className="text-[11px] text-slate-400">{sub}</span>}
    </div>
  );
}

export function Button({ children, variant = "primary", className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const variants = {
    primary: "bg-brand-600 text-white hover:bg-brand-700 shadow-sm",
    secondary: "bg-white text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-50",
    danger: "bg-rose-600 text-white hover:bg-rose-700 shadow-sm",
    ghost: "text-slate-600 hover:bg-slate-100",
  };
  return (
    <button {...props} className={clsx("inline-flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50", variants[variant], className)}>
      {children}
    </button>
  );
}

export const inputClass = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

export function Empty({ children }: { children: ReactNode }) {
  return <div className="flex h-full min-h-24 items-center justify-center rounded-lg border border-dashed border-slate-200 p-6 text-center text-sm text-slate-400">{children}</div>;
}

export function Spinner({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 p-8 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600" />
      {label}
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
      {error.includes("Failed to fetch") ? "The server is waking up (free hosting sleeps when idle). This takes up to a minute." : error}
      {onRetry && <button className="ml-2 font-medium underline" onClick={onRetry}>Retry</button>}
    </div>
  );
}
