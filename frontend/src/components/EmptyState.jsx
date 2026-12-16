import Icon from "./Icon.jsx";

export default function EmptyState({ icon = "inbox", title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 px-6 py-14 text-center">
      <div className="mb-4 rounded-2xl bg-slate-800/60 p-3 text-slate-500">
        <Icon name={icon} className="h-7 w-7" />
      </div>
      <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
