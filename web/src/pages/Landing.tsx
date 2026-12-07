import {
  Activity, ArrowRight, BookOpen, Brain, Building2, Code2, Ear, Gauge, Headphones, Languages, Lock, MessageCircle, Mic,
  PhoneIncoming, ShieldCheck, Sparkles, Users, Webhook,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Logo } from "../components/Layout";
import { useAuth } from "../lib/auth";
import DemoButtons from "./DemoButtons";

const FEATURES = [
  { icon: Mic, title: "Live captions, any call", body: "Browser mic, a shared softphone / Meet / WhatsApp Web tab, or your dialer through the API. Whisper and Sarvam AI cover 10+ Indian languages." },
  { icon: Brain, title: "AI on every utterance", body: "PII redaction, Hinglish-aware sentiment, intent classification and escalation-risk scoring in under 50 ms per line." },
  { icon: Sparkles, title: "Agent assist", body: "Next-best-action tips, compliance nudges and the right knowledge-base article while the customer is still talking." },
  { icon: Ear, title: "Live floor + whisper", body: "Supervisors see every call by risk, get alerts the moment one turns, listen in and send private coaching notes." },
  { icon: Gauge, title: "100% QA coverage", body: "A weighted 17-point scorecard on every call with transcript-cited evidence, not the usual 2% random sample." },
  { icon: MessageCircle, title: "Self-service bot", body: "A public support page per company that answers from your knowledge base and books a human callback when needed." },
];

const ROLES = [
  { icon: Headphones, role: "Agents", items: ["Console with live AI coaching", "Wrap-up with dispositions", "Own calls, scores and callbacks"] },
  { icon: Activity, role: "Supervisors", items: ["Live floor and agent presence", "Escalation alerts and whisper", "Team analytics and coaching focus"] },
  { icon: ShieldCheck, role: "Admins", items: ["Invite users, set roles", "API keys and signed webhooks", "Workspace settings and audit log"] },
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="min-h-full bg-white">
      <header className="absolute inset-x-0 top-0 z-10">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
          <Logo light />
          <nav className="flex items-center gap-2 text-sm">
            <a href="#features" className="hidden px-3 py-2 text-slate-300 hover:text-white sm:block">Features</a>
            <a href="#developers" className="hidden px-3 py-2 text-slate-300 hover:text-white sm:block">API</a>
            {user ? (
              <Link to="/dashboard" className="rounded-lg bg-white px-3 py-2 font-medium text-slate-900 hover:bg-slate-100">Open {user.name.split(" ")[0]}'s workspace</Link>
            ) : (
              <>
                <Link to="/login" className="px-3 py-2 font-medium text-slate-200 hover:text-white">Sign in</Link>
                <Link to="/signup" className="rounded-lg bg-white px-3 py-2 font-medium text-slate-900 hover:bg-slate-100">Get started</Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <section className="relative overflow-hidden bg-slate-950 pt-32 pb-20">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(99,102,241,.35),transparent_55%)]" />
        <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(rgba(255,255,255,.04)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.04)_1px,transparent_1px)] bg-[size:48px_48px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_75%)]" />
        <div className="relative mx-auto max-w-6xl px-6">
          <div className="mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-indigo-200"><span className="live-dot h-1.5 w-1.5 rounded-full bg-emerald-400" /> Real-time AI for Indian contact centres</span>
            <h1 className="mt-6 text-4xl font-semibold tracking-tight text-white sm:text-5xl lg:text-6xl">Every call coached live.<br /><span className="bg-gradient-to-r from-indigo-300 to-fuchsia-300 bg-clip-text text-transparent">Every call scored.</span></h1>
            <p className="mx-auto mt-6 max-w-2xl text-lg text-slate-300">VaaniDesk listens to your support calls as they happen, tells agents what to say next, warns supervisors before a customer escalates, and QA-scores 100% of conversations, in English, Hindi and Hinglish.</p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <Link to="/signup" className="inline-flex items-center gap-2 rounded-lg bg-indigo-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/30 hover:bg-indigo-400">Create your workspace <ArrowRight className="h-4 w-4" /></Link>
              <a href="#demo" className="rounded-lg border border-white/15 px-5 py-3 text-sm font-semibold text-white hover:bg-white/5">Try the live demo</a>
            </div>
          </div>

          <div className="mx-auto mt-16 max-w-5xl rounded-2xl border border-white/10 bg-white/5 p-2 shadow-2xl backdrop-blur">
            <div className="grid gap-2 rounded-xl bg-slate-900 p-4 md:grid-cols-5">
              <div className="space-y-2 md:col-span-3">
                {[
                  ["customer", "Mera recharge do baar kat gaya, this is the third time!", "negative", "billing dispute"],
                  ["agent", "I'm really sorry about that, Ankit. I can see the duplicate charge of ₹399.", "", ""],
                  ["customer", "My card number is [CARD] — please just fix it.", "negative", "PII redacted"],
                  ["agent", "I've raised the refund; it reaches your account in 3-5 days.", "", ""],
                ].map(([who, text, s, tag], i) => (
                  <div key={i} className={`flex ${who === "customer" ? "justify-end" : ""}`}>
                    <div className={`max-w-[85%] rounded-xl px-3 py-2 text-xs ${who === "customer" ? "bg-white/10 text-slate-100" : "bg-indigo-500/20 text-indigo-50"}`}>
                      <div className="mb-1 flex gap-2 text-[10px] uppercase tracking-wide text-slate-400">{who}{s && <span className="text-rose-300">{s}</span>}{tag && <span className="text-indigo-300">{tag}</span>}</div>
                      {text}
                    </div>
                  </div>
                ))}
              </div>
              <div className="space-y-2 md:col-span-2">
                <div className="rounded-xl bg-white/5 p-3"><div className="text-[10px] uppercase text-slate-400">Escalation risk</div><div className="mt-1 h-2 rounded-full bg-white/10"><div className="h-2 w-3/4 rounded-full bg-gradient-to-r from-amber-400 to-rose-500" /></div><div className="mt-1 text-xs text-rose-300">74 · repeat contact, frustration</div></div>
                <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 p-3 text-xs text-amber-100"><b>Assist:</b> Acknowledge the repeat contact and confirm the refund timeline in writing.</div>
                <div className="rounded-xl border border-indigo-400/30 bg-indigo-400/10 p-3 text-xs text-indigo-100"><b>Supervisor whisper:</b> Offer the ₹50 goodwill credit.</div>
                <div className="flex items-center justify-between rounded-xl bg-white/5 p-3 text-xs text-slate-300">Live QA score <span className="text-lg font-semibold text-emerald-300">86 A</span></div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="demo" className="border-b border-slate-100 bg-slate-50 py-16">
        <div className="mx-auto max-w-5xl px-6">
          <h2 className="text-center text-2xl font-semibold tracking-tight text-slate-900">See it from every seat</h2>
          <p className="mx-auto mt-2 max-w-2xl text-center text-sm text-slate-500">One click into the demo workspace. Open the agent and supervisor in two tabs and watch alerts, captions and coaching travel between them in real time.</p>
          <div className="mt-8"><DemoButtons /></div>
        </div>
      </section>

      <section id="features" className="py-20">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="text-3xl font-semibold tracking-tight text-slate-900">Built for the call, not after it</h2>
          <p className="mt-2 max-w-2xl text-slate-500">Most QA tools score a handful of recordings days later. VaaniDesk works while the customer is still on the line.</p>
          <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <div key={title} className="rounded-2xl border border-slate-200 p-6 transition hover:shadow-md">
                <span className="inline-flex rounded-xl bg-brand-50 p-2.5 text-brand-600"><Icon className="h-5 w-5" /></span>
                <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-500">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="bg-slate-50 py-20">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="text-3xl font-semibold tracking-tight text-slate-900">The right tools for every role</h2>
          <p className="mt-2 max-w-2xl text-slate-500">Role-based access out of the box. Agents only ever see their own calls; each company's data is isolated in its own workspace.</p>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {ROLES.map(({ icon: Icon, role, items }) => (
              <div key={role} className="rounded-2xl border border-slate-200 bg-white p-6">
                <div className="flex items-center gap-2 font-semibold text-slate-900"><Icon className="h-5 w-5 text-brand-600" /> {role}</div>
                <ul className="mt-4 space-y-2 text-sm text-slate-600">{items.map((i) => <li key={i} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" />{i}</li>)}</ul>
              </div>
            ))}
          </div>
          <div className="mt-10 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
            {[[Lock, "JWT sessions, PBKDF2 hashing, rate-limited sign-in"], [Building2, "Multi-tenant workspaces"], [Languages, "English, Hindi, Hinglish + 8 Indian languages"], [PhoneIncoming, "Callback queue with assignment"]].map(([Icon, t], i) => {
              const I = Icon as typeof Lock;
              return <div key={i} className="flex items-center gap-3 rounded-xl bg-white p-4 text-slate-600 ring-1 ring-slate-200"><I className="h-5 w-5 shrink-0 text-brand-600" />{t as string}</div>;
            })}
          </div>
        </div>
      </section>

      <section id="developers" className="py-20">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-2 text-sm font-medium text-brand-600"><Code2 className="h-4 w-4" /> Integrations</span>
            <h2 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">Plugs into your dialer</h2>
            <p className="mt-3 text-slate-500">Stream transcript segments from Exotel, Ozonetel, Twilio or any CCaaS with a workspace API key and get live insights back. Completed calls fire a signed <code className="rounded bg-slate-100 px-1">call.completed</code> webhook to your CRM.</p>
            <div className="mt-6 flex gap-4 text-sm text-slate-600"><span className="flex items-center gap-2"><Webhook className="h-4 w-4 text-brand-600" /> HMAC-signed webhooks</span><span className="flex items-center gap-2"><BookOpen className="h-4 w-4 text-brand-600" /> OpenAPI docs</span></div>
          </div>
          <pre className="overflow-x-auto rounded-2xl bg-slate-950 p-6 text-xs leading-relaxed text-slate-300"><code>{`curl -X POST $VAANIDESK/api/v1/calls \\
  -H "X-API-Key: vd_live_..." \\
  -d '{"agent_email":"priya@acme.in","customer_name":"Ankit"}'

curl -X POST $VAANIDESK/api/v1/calls/$ID/segments \\
  -H "X-API-Key: vd_live_..." \\
  -d '{"segments":[{"speaker":"customer",
       "text":"Mera refund abhi tak nahi aaya"}]}'

# -> {"insights": {"sentiment": -0.61, "intent": "refund_request",
#      "risk": 58, "suggestions": [...], "articles": [...]}}`}</code></pre>
        </div>
      </section>

      <section className="bg-slate-950 py-16">
        <div className="mx-auto flex max-w-5xl flex-col items-center gap-6 px-6 text-center">
          <h2 className="text-3xl font-semibold tracking-tight text-white">Set up your team in two minutes</h2>
          <div className="flex flex-wrap justify-center gap-3">
            <Link to="/signup" className="inline-flex items-center gap-2 rounded-lg bg-indigo-500 px-5 py-3 text-sm font-semibold text-white hover:bg-indigo-400"><Users className="h-4 w-4" /> Create a workspace</Link>
            <Link to="/support/vaanitel" className="rounded-lg border border-white/15 px-5 py-3 text-sm font-semibold text-white hover:bg-white/5">Chat with the demo support bot</Link>
          </div>
          <p className="text-xs text-slate-500">VaaniDesk · FastAPI, WebSockets, scikit-learn, React, PostgreSQL</p>
        </div>
      </section>
    </div>
  );
}
