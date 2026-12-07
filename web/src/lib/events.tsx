import clsx from "clsx";
import { AlertTriangle, Bell, CheckCircle2, Info, MessageSquareQuote, PhoneIncoming, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "./auth";
import { useSocket, type SocketStatus } from "./hooks";

/* One authenticated event socket per signed-in tab. Pages subscribe to the
   events they care about; important ones also surface as toasts. */

type Listener = (msg: any) => void;
export type ToastTone = "info" | "success" | "warning" | "danger";
interface Toast { id: number; tone: ToastTone; title: string; body?: string; href?: string }
interface Notice { id: number; title: string; body?: string; at: Date; href?: string; tone: ToastTone }

interface EventsState {
  status: SocketStatus;
  subscribe: (fn: Listener) => () => void;
  toast: (t: Omit<Toast, "id">) => void;
  notices: Notice[];
  unread: number;
  markRead: () => void;
}

const Ctx = createContext<EventsState | null>(null);
let seq = 0;

export function EventsProvider({ children }: { children: ReactNode }) {
  const { user, setUser } = useAuth();
  const listeners = useRef(new Set<Listener>());
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [unread, setUnread] = useState(0);
  const navigate = useNavigate();

  const toast = useCallback((t: Omit<Toast, "id">) => {
    const id = ++seq;
    setToasts((x) => [...x.slice(-3), { ...t, id }]);
    setNotices((n) => [{ id, title: t.title, body: t.body, href: t.href, tone: t.tone, at: new Date() }, ...n].slice(0, 30));
    setUnread((u) => u + 1);
    setTimeout(() => setToasts((x) => x.filter((y) => y.id !== id)), 6500);
  }, []);

  const { status } = useSocket(user ? "/ws/events" : null, (msg) => {
    listeners.current.forEach((fn) => fn(msg));
    if (msg.type === "alert") toast({ tone: "danger", title: msg.title ?? "Escalation risk", body: msg.message, href: "/floor" });
    if (msg.type === "callback_created") toast({ tone: "info", title: "New callback request", body: `${msg.callback.name}: ${msg.callback.reason?.slice(0, 90) || "no reason given"}`, href: "/callbacks" });
    if (msg.type === "callback_assigned") toast({ tone: "info", title: "Callback assigned to you", body: msg.callback.name, href: "/callbacks" });
    if (msg.type === "agent_status" && user && msg.user.id === user.id) setUser({ ...user, status: msg.user.status });
  });

  const subscribe = useCallback((fn: Listener) => {
    listeners.current.add(fn);
    return () => { listeners.current.delete(fn); };
  }, []);

  return (
    <Ctx.Provider value={{ status, subscribe, toast, notices, unread, markRead: () => setUnread(0) }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className={clsx("fade-in pointer-events-auto flex gap-3 rounded-xl border bg-white p-3 shadow-lg", {
            "border-rose-200": t.tone === "danger", "border-amber-200": t.tone === "warning", "border-emerald-200": t.tone === "success", "border-slate-200": t.tone === "info",
          })}>
            <ToneIcon tone={t.tone} />
            <button className="min-w-0 flex-1 text-left" onClick={() => t.href && navigate(t.href)}>
              <div className="text-sm font-semibold text-slate-800">{t.title}</div>
              {t.body && <div className="mt-0.5 line-clamp-2 text-xs text-slate-500">{t.body}</div>}
            </button>
            <button aria-label="Dismiss" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}><X className="h-4 w-4 text-slate-400" /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export function ToneIcon({ tone }: { tone: ToastTone }) {
  if (tone === "danger") return <AlertTriangle className="h-5 w-5 shrink-0 text-rose-500" />;
  if (tone === "warning") return <MessageSquareQuote className="h-5 w-5 shrink-0 text-amber-500" />;
  if (tone === "success") return <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-500" />;
  return <Info className="h-5 w-5 shrink-0 text-brand-500" />;
}

export function useEvents(): EventsState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useEvents outside EventsProvider");
  return ctx;
}

/** Subscribe a component to the event feed. */
export function useEvent(fn: Listener) {
  const { subscribe } = useEvents();
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => subscribe((m) => ref.current(m)), [subscribe]);
}

export { Bell, PhoneIncoming };
