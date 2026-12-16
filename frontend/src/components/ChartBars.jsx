export function DistributionBars({ items }) {
  const max = Math.max(1, ...items.map((item) => item.value));
  return (
    <div className="space-y-3">
      {items.map((item) => (
        <div key={item.label}>
          <div className="mb-1 flex items-center justify-between text-xs">
            <span className="text-slate-400">{item.label}</span>
            <span className="font-semibold text-slate-200">{item.value}</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className={`h-full rounded-full ${item.color || "bg-brand-500"}`}
              style={{ width: `${(item.value / max) * 100}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TrendChart({ data }) {
  const max = Math.max(1, ...data.map((d) => d.spam + d.ham));
  return (
    <div className="flex h-40 items-end gap-3">
      {data.map((day) => {
        const total = day.spam + day.ham;
        const spamHeight = total ? (day.spam / max) * 100 : 0;
        const hamHeight = total ? (day.ham / max) * 100 : 0;
        return (
          <div key={day.date} className="flex flex-1 flex-col items-center gap-2">
            <div className="flex h-28 w-full items-end justify-center gap-0.5">
              <div
                className="w-2.5 rounded-t bg-rose-500/80"
                style={{ height: `${Math.max(spamHeight, day.spam ? 4 : 0)}%` }}
                title={`${day.spam} SPAM`}
              />
              <div
                className="w-2.5 rounded-t bg-emerald-500/80"
                style={{ height: `${Math.max(hamHeight, day.ham ? 4 : 0)}%` }}
                title={`${day.ham} HAM`}
              />
            </div>
            <span className="text-[10px] text-slate-500">{day.date.slice(5)}</span>
          </div>
        );
      })}
      {data.length === 0 && <p className="text-sm text-slate-500">Aucune donnée</p>}
    </div>
  );
}
