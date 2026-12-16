const TONES = {
  spam: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  phishing: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  high: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  danger: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
  ham: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  legit: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  low: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  success: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  verify: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  medium: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  warning: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  unknown: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
  neutral: "bg-slate-700/40 text-slate-300 ring-slate-600/40",
  brand: "bg-brand-500/15 text-brand-300 ring-brand-500/30",
  email: "bg-cyan-500/15 text-cyan-300 ring-cyan-500/30",
  sms: "bg-violet-500/15 text-violet-300 ring-violet-500/30",
};

export function toneForLabel(prediction) {
  return prediction === "SPAM" ? "spam" : prediction === "HAM" ? "ham" : "neutral";
}

export function toneForUrl(label) {
  if (label === "PHISHING") return "phishing";
  if (label === "LEGITIMATE") return "legit";
  if (label === "A_VERIFIER") return "verify";
  return "neutral";
}

export function toneForRisk(risk) {
  if (risk === "HIGH") return "high";
  if (risk === "MEDIUM") return "medium";
  if (risk === "LOW") return "low";
  return "unknown";
}

export default function Badge({ tone = "neutral", children, className = "" }) {
  return <span className={`chip ring-1 ${TONES[tone] || TONES.neutral} ${className}`}>{children}</span>;
}
