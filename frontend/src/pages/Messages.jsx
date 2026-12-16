import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import Badge, { toneForLabel, toneForRisk } from "../components/Badge.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { formatDate, percent, riskLabel } from "../lib/format.js";

const PAGE_SIZE = 20;
const CHANNELS = [
  { value: "", label: "Tous" },
  { value: "EMAIL", label: "Emails" },
  { value: "SMS", label: "SMS" },
];

export default function Messages() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const importId = searchParams.get("import_id") || "";
  const [channel, setChannel] = useState("");
  const [label, setLabel] = useState("");
  const [risk, setRisk] = useState("");
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState({ total: 0, items: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search.trim()), 350);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setOffset(0);
  }, [channel, label, risk, debounced, importId]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (channel) params.set("source_type", channel);
    if (label) params.set("label", label);
    if (risk) params.set("risk", risk);
    if (debounced) params.set("search", debounced);
    if (importId) params.set("import_id", importId);
    api
      .get(`/messages?${params.toString()}`)
      .then((result) => active && setData(result))
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [channel, label, risk, debounced, offset, importId]);

  const start = data.total === 0 ? 0 : offset + 1;
  const end = Math.min(offset + PAGE_SIZE, data.total);

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-2xl font-bold text-slate-100">Messages</h2>
          <p className="mt-1 text-sm text-slate-400">
            {data.total} message{data.total > 1 ? "s" : ""} analysé{data.total > 1 ? "s" : ""}.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/imports" className="btn-secondary">
            <Icon name="upload" className="h-4 w-4" />
            Importer
          </Link>
          <Link to="/links" className="btn-primary">
            <Icon name="link" className="h-4 w-4" />
            Analyser une URL
          </Link>
        </div>
      </div>

      {importId && (
        <div className="flex items-center gap-3 rounded-xl border border-brand-500/30 bg-brand-500/10 px-4 py-2.5 text-sm text-brand-200">
          <Icon name="upload" className="h-4 w-4" />
          Filtré sur l'import #{importId}
          <button
            className="ml-auto font-semibold text-brand-300 hover:text-brand-100"
            onClick={() => setSearchParams({})}
          >
            Retirer le filtre
          </button>
        </div>
      )}

      <div className="card p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950/50 p-1">
            {CHANNELS.map((item) => (
              <button
                key={item.value}
                onClick={() => setChannel(item.value)}
                className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
                  channel === item.value
                    ? "bg-brand-600 text-white"
                    : "text-slate-400 hover:text-slate-100"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="relative flex-1">
            <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <input
              className="input pl-9"
              placeholder="Rechercher un expéditeur, un objet ou un contenu…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>

          <select className="input lg:w-44" value={label} onChange={(event) => setLabel(event.target.value)}>
            <option value="">Tous les verdicts</option>
            <option value="SPAM">SPAM</option>
            <option value="HAM">HAM</option>
          </select>
          <select className="input lg:w-44" value={risk} onChange={(event) => setRisk(event.target.value)}>
            <option value="">Tous les risques</option>
            <option value="HIGH">Risque élevé</option>
            <option value="MEDIUM">Risque moyen</option>
            <option value="LOW">Risque faible</option>
          </select>
        </div>
      </div>

      {error && <div className="card border-rose-500/30 p-4 text-sm text-rose-200">{error}</div>}

      <div className="card overflow-hidden">
        {loading ? (
          <div className="flex h-64 items-center justify-center">
            <Spinner className="h-7 w-7" />
          </div>
        ) : data.items.length === 0 ? (
          <EmptyState
            icon="mail"
            title="Aucun message trouvé"
            description="Ajustez vos filtres, importez un fichier ou connectez Gmail pour commencer l'analyse."
            action={
              <Link to="/imports" className="btn-primary">
                <Icon name="upload" className="h-4 w-4" />
                Importer des messages
              </Link>
            }
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-sm">
                <thead>
                  <tr className="border-b border-slate-800">
                    <th className="table-head">Canal</th>
                    <th className="table-head">Expéditeur / Objet</th>
                    <th className="table-head">Verdict</th>
                    <th className="table-head">Liens</th>
                    <th className="table-head">Reçu le</th>
                    <th className="table-head text-right">Détail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.items.map((message) => (
                    <tr
                      key={message.id}
                      className="cursor-pointer transition hover:bg-slate-800/40"
                      onClick={() => navigate(`/messages/${message.id}`)}
                    >
                      <td className="px-4 py-3">
                        <Badge tone={message.source_type === "EMAIL" ? "email" : "sms"}>
                          {message.source_type}
                        </Badge>
                      </td>
                      <td className="max-w-md px-4 py-3">
                        <p className="truncate font-medium text-slate-200">
                          {message.subject || message.content_preview || "(sans objet)"}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          {message.sender || "Expéditeur inconnu"}
                          {message.import_id ? ` · import #${message.import_id}` : ""}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-col gap-1">
                          <Badge tone={toneForLabel(message.prediction)}>{message.prediction || "—"}</Badge>
                          {message.confidence_score !== null && (
                            <span className="text-[11px] text-slate-500">
                              {percent(message.confidence_score, 1)}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        {message.links_count > 0 ? (
                          <div className="flex items-center gap-2">
                            <Badge tone={toneForRisk(message.max_link_risk)}>
                              {riskLabel(message.max_link_risk)}
                            </Badge>
                            <span className="text-xs text-slate-500">{message.links_count}</span>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-600">Aucun</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-400">
                        {formatDate(message.received_at)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Icon name="external" className="ml-auto h-4 w-4 text-slate-500" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
              <span>
                {start}–{end} sur {data.total}
              </span>
              <div className="flex gap-2">
                <button
                  className="btn-secondary !px-3 !py-1.5"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                >
                  Précédent
                </button>
                <button
                  className="btn-secondary !px-3 !py-1.5"
                  disabled={end >= data.total}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                >
                  Suivant
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

