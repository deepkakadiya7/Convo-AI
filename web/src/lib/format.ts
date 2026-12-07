export const fmtDuration = (sec: number) => {
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
};

export const fmtOffset = (ms: number) => fmtDuration(Math.floor(ms / 1000));

export const fmtDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "-";

export const fmtShortDate = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });

export const LANGUAGES: { code: string; label: string }[] = [
  { code: "en-IN", label: "English (India)" },
  { code: "hi-IN", label: "Hindi / Hinglish" },
  { code: "gu-IN", label: "Gujarati" },
  { code: "mr-IN", label: "Marathi" },
  { code: "ta-IN", label: "Tamil" },
  { code: "te-IN", label: "Telugu" },
  { code: "kn-IN", label: "Kannada" },
  { code: "bn-IN", label: "Bengali" },
  { code: "en-US", label: "English (US)" },
];

export const scoreColor = (score: number | null | undefined) =>
  score == null ? "text-slate-400" : score >= 80 ? "text-emerald-600" : score >= 60 ? "text-amber-600" : "text-rose-600";

export const riskColor = (risk: number) => (risk >= 70 ? "bg-rose-500" : risk >= 45 ? "bg-amber-500" : "bg-emerald-500");

export const sentimentColor = (v: number) => (v >= 0.05 ? "#10b981" : v <= -0.05 ? "#f43f5e" : "#94a3b8");
