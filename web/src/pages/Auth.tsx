import { ArrowRight, Loader2 } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { Logo } from "../components/Layout";
import { Button, inputClass } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import DemoButtons from "./DemoButtons";

function Shell({ title, subtitle, children }: { title: string; subtitle: ReactNode; children: ReactNode }) {
  return (
    <div className="grid min-h-full lg:grid-cols-2">
      <div className="flex flex-col justify-center px-6 py-10 sm:px-12">
        <div className="mx-auto w-full max-w-md">
          <Link to="/"><Logo /></Link>
          <h1 className="mt-10 text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
          <p className="mt-1 text-sm text-slate-500">{subtitle}</p>
          <div className="mt-8">{children}</div>
        </div>
      </div>
      <div className="hidden flex-col justify-center bg-slate-950 bg-[radial-gradient(ellipse_at_top_right,rgba(99,102,241,.35),transparent_60%)] p-12 lg:flex">
        <h2 className="text-xl font-semibold text-white">Explore the demo workspace</h2>
        <p className="mt-2 mb-6 max-w-lg text-sm text-slate-400">VaaniTel, a fictional telecom with 10 people and 160 analysed calls. One click, no password, each role sees a different product.</p>
        <DemoButtons dark />
      </div>
    </div>
  );
}

export function Login() {
  const { user, signIn } = useAuth();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (user) return <Navigate to={params.get("next") || "/dashboard"} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      signIn(await api.login(email.trim(), password));
      navigate(params.get("next") || "/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell title="Sign in" subtitle={<>New here? <Link to="/signup" className="font-medium text-brand-600">Create a workspace</Link> for your team.</>}>
      <form onSubmit={submit} className="grid gap-4">
        <label className="grid gap-1 text-sm"><span className="font-medium text-slate-700">Work email</span>
          <input className={inputClass} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm"><span className="font-medium text-slate-700">Password</span>
          <input className={inputClass} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p className="rounded-lg bg-rose-50 p-2 text-sm text-rose-700">{error.includes("fetch") ? "Can't reach the server yet (it may be waking up). Try again in a moment." : error}</p>}
        <Button type="submit" disabled={busy} className="py-2.5">{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <>Sign in <ArrowRight className="h-4 w-4" /></>}</Button>
      </form>
      <div className="mt-8 lg:hidden"><p className="mb-3 text-sm font-medium text-slate-700">Or explore the demo workspace</p><DemoButtons /></div>
    </Shell>
  );
}

export function Signup() {
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ company: "", name: "", email: "", password: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (user) return <Navigate to="/dashboard" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      signIn(await api.signup({ ...form, email: form.email.trim() }));
      navigate("/dashboard?welcome=1");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  const field = (key: keyof typeof form, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <label className="grid gap-1 text-sm"><span className="font-medium text-slate-700">{label}</span>
      <input className={inputClass} required value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} {...props} />
    </label>
  );

  return (
    <Shell title="Create your workspace" subtitle={<>Free. You become the admin and can invite supervisors and agents. Already have an account? <Link to="/login" className="font-medium text-brand-600">Sign in</Link></>}>
      <form onSubmit={submit} className="grid gap-4">
        {field("company", "Company name", { placeholder: "Acme Telecom", maxLength: 120 })}
        {field("name", "Your name", { autoComplete: "name", maxLength: 120 })}
        {field("email", "Work email", { type: "email", autoComplete: "email" })}
        {field("password", "Password", { type: "password", autoComplete: "new-password", minLength: 8 })}
        <p className="-mt-2 text-xs text-slate-400">At least 8 characters, with an uppercase letter and a number.</p>
        {error && <p className="rounded-lg bg-rose-50 p-2 text-sm text-rose-700">{error}</p>}
        <Button type="submit" disabled={busy} className="py-2.5">{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <>Create workspace <ArrowRight className="h-4 w-4" /></>}</Button>
      </form>
    </Shell>
  );
}
