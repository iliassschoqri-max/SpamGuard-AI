import Icon from "./Icon.jsx";

const ACCENTS = {
  brand: "text-brand-300 bg-brand-500/10",
  cyan: "text-cyan-300 bg-cyan-500/10",
  violet: "text-violet-300 bg-violet-500/10",
  rose: "text-rose-300 bg-rose-500/10",
  amber: "text-amber-300 bg-amber-500/10",
  emerald: "text-emerald-300 bg-emerald-500/10",
};

export default function StatCard({ icon = "shield", label, value, hint, accent = "brand" }) {
  return (
    <div className="card card-hover p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
          <p className="mt-2 text-3xl font-bold text-slate-100">{value}</p>
        </div>
        <span className={`rounded-xl p-2.5 ${ACCENTS[accent] || ACCENTS.brand}`}>
          <Icon name={icon} className="h-5 w-5" />
        </span>
      </div>
      {hint && <p className="mt-3 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}
