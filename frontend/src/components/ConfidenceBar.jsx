import { percent } from "../lib/format.js";

const COLORS = {
  spam: "from-rose-500 to-rose-400",
  ham: "from-emerald-500 to-emerald-400",
  phishing: "from-rose-500 to-rose-400",
  legit: "from-emerald-500 to-emerald-400",
  verify: "from-amber-500 to-amber-400",
  brand: "from-brand-500 to-cyan-400",
};

export default function ConfidenceBar({ value = 0, tone = "brand", label = "Confiance" }) {
  const width = Math.max(0, Math.min(1, Number(value) || 0)) * 100;
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between text-xs">
        <span className="font-medium text-slate-400">{label}</span>
        <span className="font-semibold text-slate-200">{percent(value, 1)}</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className={`h-full rounded-full bg-gradient-to-r ${COLORS[tone] || COLORS.brand}`}
          style={{ width: `${width}%` }}
        />
      </div>
    </div>
  );
}
