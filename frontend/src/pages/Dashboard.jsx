import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import Badge, { toneForLabel, toneForRisk, toneForUrl } from "../components/Badge.jsx";
import { DistributionBars, TrendChart } from "../components/ChartBars.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import StatCard from "../components/StatCard.jsx";
import { formatDate, percent, riskLabel, urlLabel } from "../lib/format.js";

function ModelCard({ title, model, accent = "brand" }) {
  const f1 = model?.metrics?.f1 ?? model?.metrics?.test_f1;
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</span>
        <Badge tone={model?.stage === "fallback" ? "warning" : "success"}>{model?.stage || "champion"}</Badge>
      </div>
      <p className="mt-2 truncate text-sm font-semibold text-slate-200">{model?.name}</p>
      <p className="text-xs text-slate-500">version {model?.version || "—"}</p>
      <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
        <span>F1 (test)</span>
        <span className="font-semibold text-slate-200">{f1 !== undefined ? percent(f1, 2) : "—"}</span>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  async function load(isRefresh = false) {
    isRefresh ? setRefreshing(true) : setLoading(true);
    setError("");
    try {
      const data = await api.get("/statistics");
      setStats(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    const id = setInterval(() => load(true), 15000);
    const onRefresh = () => load(true);
    window.addEventListener('spamguard:data-refresh', onRefresh);
    return () => {
      clearInterval(id);
      window.removeEventListener('spamguard:data-refresh', onRefresh);
    };
  }, []);

  if (loading) {
    return (
      <div className="flex h-72 items-center justify-center">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="card p-6 text-sm text-rose-200">
        {error}
        <button className="btn-secondary ml-4" onClick={() => load()}>
          Réessayer
        </button>
      </div>
    );
  }

  const totals = stats?.totals || {};
  const links = stats?.links || {};
  const byLabel = links.by_label || {};
  const classifications = stats?.classifications || {};
  const recent = stats?.recent_messages || [];
  const alerts = stats?.alerts?.recent || [];
  const hasMessages = (totals.messages || 0) > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-2xl font-bold text-slate-100">Vue d'ensemble</h2>
          <p className="mt-1 text-sm text-slate-400">
            Emails Gmail et SMS Gateway analysés par NLP, liens évalués indépendamment.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary" onClick={() => load(true)} disabled={refreshing}>
            <Icon name="refresh" className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            Actualiser
          </button>
          <Link to="/settings" className="btn-primary">
            <Icon name="settings" className="h-4 w-4" />
            Connexions
          </Link>
        </div>
      </div>

      {!hasMessages && (
        <div className="card overflow-hidden">
          <div className="grid gap-4 p-6 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { to: "/settings", icon: "mail", label: "Connecter Gmail", desc: "OAuth 2.0 sécurisé" },
              { to: "/settings", icon: "message", label: "Simuler un SMS", desc: "Via webhook Gateway" },
              { to: "/imports", icon: "upload", label: "Importer un fichier", desc: "CSV, JSON ou TXT" },
              { to: "/links", icon: "link", label: "Analyser une URL", desc: "Modèle de phishing" },
            ].map((item) => (
              <Link key={item.label} to={item.to} className="card-hover rounded-xl border border-slate-800 bg-slate-950/40 p-4">
                <div className="mb-3 inline-flex rounded-lg bg-brand-500/10 p-2 text-brand-300">
                  <Icon name={item.icon} className="h-5 w-5" />
                </div>
                <p className="text-sm font-semibold text-slate-200">{item.label}</p>
                <p className="text-xs text-slate-500">{item.desc}</p>
              </Link>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon="mail" label="Messages analysés" value={totals.messages ?? 0} accent="brand" hint="Email + SMS" />
        <StatCard
          icon="mail"
          label="Emails"
          value={totals.email ?? 0}
          accent="cyan"
          hint={`${stats?.by_channel?.EMAIL?.spam ?? 0} SPAM · ${stats?.by_channel?.EMAIL?.ham ?? 0} HAM`}
        />
        <StatCard
          icon="message"
          label="SMS"
          value={totals.sms ?? 0}
          accent="violet"
          hint={`${stats?.by_channel?.SMS?.spam ?? 0} SPAM · ${stats?.by_channel?.SMS?.ham ?? 0} HAM`}
        />
        <StatCard
          icon="alert"
          label="Liens PHISHING"
          value={byLabel.PHISHING ?? 0}
          accent="rose"
          hint={`${totals.links ?? 0} liens analysés au total`}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="card p-6">
            <div className="mb-5 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-100">Tendance (7 derniers jours)</h3>
                <p className="text-xs text-slate-500">SPAM vs HAM</p>
              </div>
              <div className="flex items-center gap-4 text-xs text-slate-400">
                <span className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> SPAM
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> HAM
                </span>
              </div>
            </div>
            <TrendChart data={stats?.trend || []} />
          </div>

          <div className="card overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
              <h3 className="text-sm font-semibold text-slate-100">Derniers messages</h3>
              <Link to="/messages" className="text-xs font-semibold text-brand-300 hover:text-brand-200">
                Tout voir →
              </Link>
            </div>
            {recent.length === 0 ? (
              <p className="px-6 py-10 text-center text-sm text-slate-500">
                Aucun message analysé pour le moment.
              </p>
            ) : (
              <div className="divide-y divide-slate-800/70">
                {recent.map((message) => (
                  <Link
                    key={message.id}
                    to={`/messages/${message.id}`}
                    className="flex items-center gap-4 px-6 py-3.5 transition hover:bg-slate-800/40"
                  >
                    <Badge tone={message.source_type === "EMAIL" ? "email" : "sms"}>
                      {message.source_type}
                    </Badge>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-200">
                        {message.subject || message.content_preview || "(sans objet)"}
                      </p>
                      <p className="truncate text-xs text-slate-500">
                        {message.sender || "Expéditeur inconnu"} · {formatDate(message.received_at)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={toneForLabel(message.prediction)}>{message.prediction || "—"}</Badge>
                      {message.max_link_risk && (
                        <Badge tone={toneForRisk(message.max_link_risk)}>
                          Lien {riskLabel(message.max_link_risk)}
                        </Badge>
                      )}
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-6">
          <div className="card p-6">
            <h3 className="mb-4 text-sm font-semibold text-slate-100">Verdicts des messages</h3>
            <DistributionBars
              items={[
                { label: "SPAM", value: classifications.spam ?? 0, color: "bg-rose-500" },
                { label: "HAM", value: classifications.ham ?? 0, color: "bg-emerald-500" },
              ]}
            />
            <h3 className="mb-4 mt-6 text-sm font-semibold text-slate-100">Verdicts des liens</h3>
            <DistributionBars
              items={[
                { label: "PHISHING", value: byLabel.PHISHING ?? 0, color: "bg-rose-500" },
                { label: "À VÉRIFIER", value: byLabel.A_VERIFIER ?? 0, color: "bg-amber-500" },
                { label: "LÉGITIME", value: byLabel.LEGITIMATE ?? 0, color: "bg-emerald-500" },
              ]}
            />
          </div>

          <div className="card p-6">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">Alertes</h3>
              <Link to="/notifications" className="text-xs font-semibold text-brand-300 hover:text-brand-200">
                Tout voir
              </Link>
            </div>
            {alerts.length === 0 ? (
              <p className="text-sm text-slate-500">Aucune alerte. Tout est calme.</p>
            ) : (
              <ul className="space-y-2.5">
                {alerts.map((alert) => (
                  <li key={alert.id} className="flex items-start gap-2.5 text-sm">
                    <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${alert.is_read ? "bg-slate-600" : "bg-amber-400"}`} />
                    <span className="text-slate-300">{alert.notification_text}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="card p-6">
            <h3 className="mb-4 text-sm font-semibold text-slate-100">Modèles actifs</h3>
            <div className="space-y-3">
              <ModelCard title="NLP (SPAM / HAM)" model={stats?.models?.nlp} />
              <ModelCard title="URL (PHISHING)" model={stats?.models?.url} />
            </div>
            <Link to="/links" className="mt-4 block text-xs font-semibold text-brand-300 hover:text-brand-200">
              Tester l'analyseur de liens →
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

