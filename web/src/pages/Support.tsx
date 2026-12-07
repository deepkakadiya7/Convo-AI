import clsx from "clsx";
import { Mic, MicOff, PhoneCall, Send, Star } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Logo } from "../components/Layout";
import { Button, inputClass } from "../components/ui";
import { api, type Utterance } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { LANGUAGES } from "../lib/format";
import { useStreamingSpeech } from "../lib/hooks";

/** Customer-facing self-service assistant with voice input, human callback and rating. */
export default function Support() {
  const { slug = "vaanitel" } = useParams();
  const info = useAsync(() => api.publicOrg(slug), [slug]);
  const [callId, setCallId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Utterance[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [escalate, setEscalate] = useState(false);
  const [language, setLanguage] = useState("en-IN");
  const [callback, setCallback] = useState({ name: "", phone: "", sent: false });
  const [rating, setRating] = useState<number | null>(null);
  const [closed, setClosed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const startSession = async () => {
    try {
      const s = await api.chatStart(slug, "Guest", language);
      setCallId(s.call_id);
      setMessages(s.messages);
      setError(null);
    } catch {
      setError("The assistant is waking up (free hosting sleeps when idle). Please wait a few seconds and retry.");
    }
  };
  useEffect(() => { void startSession(); }, [slug]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [messages.length, escalate]);

  const send = async (msg: string) => {
    if (!callId || !msg.trim() || busy) return;
    setBusy(true);
    setText("");
    try {
      const r = await api.chatSend(slug, callId, msg.trim());
      setMessages((m) => [...m, ...r.messages]);
      if (r.escalate) setEscalate(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const speech = useStreamingSpeech(language, (t) => void send(t));

  const requestCallback = async () => {
    if (!callId || callback.phone.replace(/\D/g, "").length < 10) return setError("Please enter a valid 10-digit phone number.");
    try {
      await api.chatCallback(slug, callId, { name: callback.name || "Customer", phone: callback.phone, reason: messages.filter((m) => m.speaker === "customer").map((m) => m.text).join(" / ").slice(0, 900) });
    } catch (e) {
      return setError(e instanceof Error ? e.message : String(e));
    }
    setCallback({ ...callback, sent: true });
    setError(null);
  };

  const finish = async (stars: number) => {
    setRating(stars);
    if (callId) await api.chatEnd(slug, callId, stars).catch(() => undefined);
    setClosed(true);
  };

  return (
    <div className="flex min-h-full flex-col items-center bg-gradient-to-b from-brand-50 to-slate-50 p-4">
      <div className="mt-4 w-full max-w-xl">
        <div className="mb-4 flex items-center justify-between">
          <Logo />
          <select value={language} onChange={(e) => setLanguage(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs">
            {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select>
        </div>
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-lg">
          <div className="border-b border-slate-100 bg-slate-900 px-4 py-3 text-white">
            <div className="text-sm font-semibold">{info.data?.name ?? "Customer"} Support</div>
            <div className="text-xs text-slate-400">AI assistant · answers from the company knowledge base · hands off to a human anytime</div>
          </div>
          <div className="h-[460px] space-y-3 overflow-y-auto p-4">
            {messages.map((m) => (
              <div key={m.seq} className={clsx("fade-in flex", m.speaker === "customer" ? "justify-end" : "justify-start")}>
                <div className={clsx("max-w-[85%] rounded-2xl px-3 py-2 text-sm", m.speaker === "customer" ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-800")}>{m.text}</div>
              </div>
            ))}
            {busy && <div className="text-xs text-slate-400">{info.data?.assistant_name ?? "Assistant"} is typing...</div>}
            {speech.interim && <div className="text-right text-xs italic text-slate-400">{speech.interim}...</div>}
            {escalate && !callback.sent && !closed && (
              <div className="fade-in rounded-xl border border-amber-200 bg-amber-50 p-3">
                <div className="mb-2 flex items-center gap-2 text-sm font-medium text-amber-900"><PhoneCall className="h-4 w-4" /> Get a call back from a human agent</div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <input className={inputClass} placeholder="Your name" value={callback.name} onChange={(e) => setCallback({ ...callback, name: e.target.value })} />
                  <input className={inputClass} placeholder="Phone number" inputMode="tel" value={callback.phone} onChange={(e) => setCallback({ ...callback, phone: e.target.value })} />
                </div>
                <Button className="mt-2 w-full" onClick={requestCallback}>Request callback</Button>
              </div>
            )}
            {callback.sent && <div className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">Done. An agent will call you shortly. Your request is already on the supervisor's live queue.</div>}
            {closed && <div className="rounded-xl bg-slate-50 p-3 text-center text-sm text-slate-600">Thanks for the {rating}-star rating! This conversation has been closed.</div>}
            <div ref={endRef} />
          </div>
          {error && <p className="px-4 pb-2 text-xs text-rose-600">{error} {!callId && <button className="underline" onClick={startSession}>Retry</button>}</p>}
          {!closed && (
            <div className="flex items-center gap-2 border-t border-slate-100 p-3">
              {speech.supported && (
                <button onClick={speech.listening ? speech.stop : speech.start} aria-label="Voice input" className={clsx("rounded-full p-2", speech.listening ? "bg-rose-100 text-rose-600" : "bg-slate-100 text-slate-600 hover:bg-slate-200")}>
                  {speech.listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                </button>
              )}
              <input className={clsx(inputClass, "flex-1")} placeholder="Describe your issue... (e.g. my refund hasn't come)" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send(text)} disabled={!callId} />
              <Button onClick={() => send(text)} disabled={!text.trim() || busy || !callId}><Send className="h-4 w-4" /></Button>
            </div>
          )}
          {!closed && messages.length > 2 && (
            <div className="flex items-center justify-center gap-1 border-t border-slate-100 p-2 text-xs text-slate-500">
              Done? Rate this chat:
              {[1, 2, 3, 4, 5].map((s) => <button key={s} aria-label={`${s} stars`} onClick={() => finish(s)}><Star className="h-4 w-4 text-amber-400 hover:fill-amber-400" /></button>)}
            </div>
          )}
        </div>
        {info.error && <p className="mt-4 text-center text-sm text-rose-600">This support page doesn't exist.</p>}
        {info.data?.is_demo ? (
          <p className="mt-4 text-center text-xs text-slate-400">Demo: try "my payment failed but money was debited", or "this is useless, I want a human". Sign in as a <Link className="underline" to="/login">supervisor</Link> in another tab to watch this chat on the live floor.</p>
        ) : <p className="mt-4 text-center text-xs text-slate-400">Powered by VaaniDesk</p>}
      </div>
    </div>
  );
}
