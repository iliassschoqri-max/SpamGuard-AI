import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import Badge, { toneForLabel, toneForRisk } from "../components/Badge.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { formatDate, percent, riskLabel } from "../lib/format.js";

const PAGE_SIZE = 25;

function dayKey(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "unknown";
  return date.toISOString().slice(0, 10);
}

function dayLabel(key) {
  if (key === "unknown") return "Date inconnue";
  const date = new Date(`${key}T00:00:00`);
  return date.toLocaleDateString("fr-FR", { weekday: "long", day: "2-digit", month: "long", year: "numeric" });
}

export default function History() {
  const [channel, setChannel] = useState("");
  const [label, setLabel] = useState("");
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search.trim()), 350);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: "0" });
    if (channel) params.set("source_type", channel);
    if (label) params.set("label", label);
    if (debounced) params.set("search", debounced);
    api
      .get(`/history?${params.toString()}`)
      .then((data) => {
        if (!active) return;
        setItems(data.items);
        setTotal(data.total);
        setOffset(0);
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [channel, label, debounced]);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const nextOffset = offset + PAGE_SIZE;
      const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(nextOffset) });
      if (channel) params.set("source_type", channel);
      if (label) params.set("label", label);
      if (debounced) params.set("search", debounced);
      const data = await api.get(`/history?${params.toString()}`);
      setItems((prev) => [...prev, ...data.items]);
      setOffset(nextOffset);
      setTotal(data.total);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMore(false);
    }
  }

  const groups = items.reduce((acc, item) => {
    const key = dayKey(item.received_at);
    (acc[key] = acc[key] || []).push(item);
    return acc;
  }, {});
  const orderedDays = Object.keys(groups).sort().reverse();

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Historique unifié</h2>
        <p className="mt-1 text-sm text-slate-400">
          Emails et SMS, classés du plus récent au plus ancien. {total} entrée{total > 1 ? "s" : ""}.
        </p>
      </div>

      <div className="card p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950/50 p-1">
            {[
              { value: "", label: "Tous" },
              { value: "EMAIL", label: "Emails" },
              { value: "SMS", label: "SMS" },
            ].map((item) => (
              <button
                key={item.value}
                onClick={() => setChannel(item.value)}
                className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
                  channel === item.value ? "bg-brand-600 text-white" : "text-slate-400 hover:text-slate-100"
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
              placeholder="Rechercher dans l'historique…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <select className="input lg:w-44" value={label} onChange={(event) => setLabel(event.target.value)}>
            <option value="">Tous les verdicts</option>
            <option value="SPAM">SPAM</option>
            <option value="HAM">HAM</option>
          </select>
        </div>
      </div>

      {error && <div className="card border-rose-500/30 p-4 text-sm text-rose-200">{error}</div>}

      <div className="card p-6">
        {loading ? (
          <div className="flex h-56 items-center justify-center">
            <Spinner className="h-7 w-7" />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon="history"
            title="Historique vide"
            description="Les messages analysés apparaîtront ici dès votre première importation, synchronisation Gmail ou réception SMS."
            action={
              <Link to="/imports" className="btn-primary">
                <Icon name="upload" className="h-4 w-4" />
                Importer des messages
              </Link>
            }
          />
        ) : (
          <div className="space-y-8">
            {orderedDays.map((day) => (
              <div key={day}>
                <div className="mb-3 flex items-center gap-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    {dayLabel(day)}
                  </h3>
                  <span className="h-px flex-1 bg-slate-800" />
                  <span className="text-xs text-slate-600">{groups[day].length}</span>
                </div>
                <ol className="relative space-y-3 border-l border-slate-800 pl-5">
                  {groups[day].map((item) => (
                    <li key={item.id} className="relative">
                      <span
                        className={`absolute -left-[1.42rem] top-3 h-2.5 w-2.5 rounded-full ring-4 ring-slate-900 ${
                          item.prediction === "SPAM" ? "bg-rose-500" : "bg-emerald-500"
                        }`}
                      />
                      <Link
                        to={`/messages/${item.id}`}
                        className="block rounded-xl border border-slate-800 bg-slate-950/40 p-4 transition hover:border-slate-700 hover:bg-slate-800/40"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone={item.source_type === "EMAIL" ? "email" : "sms"}>{item.source_type}</Badge>
                          <Badge tone={toneForLabel(item.prediction)}>{item.prediction || "—"}</Badge>
                          {item.max_link_risk && (
                            <Badge tone={toneForRisk(item.max_link_risk)}>
                              Lien {riskLabel(item.max_link_risk)}
                            </Badge>
                          )}
                          <span className="ml-auto text-xs text-slate-500">
                            {formatDate(item.received_at)}
                          </span>
                        </div>
                        <p className="mt-2 text-sm font-medium text-slate-200">
                          {item.subject || item.content_preview || "(sans objet)"}
                        </p>
                        <p className="text-xs text-slate-500">
                          {item.sender || "Expéditeur inconnu"}
                          {item.confidence_score !== null ? ` · confiance ${percent(item.confidence_score, 1)}` : ""}
                          {item.links_count ? ` · ${item.links_count} lien(s)` : ""}
                        </p>
                      </Link>
                    </li>
                  ))}
                </ol>
              </div>
            ))}

            {items.length < total && (
              <div className="flex justify-center">
                <button className="btn-secondary" onClick={loadMore} disabled={loadingMore}>
                  {loadingMore ? <Spinner className="h-4 w-4" /> : <Icon name="history" className="h-4 w-4" />}
                  Charger plus
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

