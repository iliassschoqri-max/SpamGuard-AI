import { useState } from "react";
import { api } from "../api/client.js";
import Badge, { toneForRisk, toneForUrl } from "../components/Badge.jsx";
import ConfidenceBar from "../components/ConfidenceBar.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { formatDate, indicatorText, percent, riskLabel, urlLabel } from "../lib/format.js";

const EXAMPLES = [
  { label: "Lien légitime", url: "https://www.google.com" },
  { label: "Phishing probable", url: "http://paypa1-secure-login.xyz/verify-account" },
  { label: "Domaine inconnu", url: "http://promo-cadeaux-2026.top/claim" },
];

function toneForConfidence(label) {
  if (label === "PHISHING") return "phishing";
  if (label === "A_VERIFIER") return "verify";
  return "legit";
}

export default function LinkAnalyzer() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    const value = url.trim();
    if (!value) {
      setError("Saisissez une URL à analyser.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await api.post("/links/analyze", { url: value });
      const entry = { ...data, _analyzedAt: new Date().toISOString() };
      setResult(entry);
      setHistory((prev) => [entry, ...prev.filter((item) => item.url !== entry.url)].slice(0, 8));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const label = result?.url_label;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Analyseur de liens</h2>
        <p className="mt-1 text-sm text-slate-400">
          Évaluation indépendante par modèle ML + règles de sécurité. Aucun lien n'est ouvert ni visité.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <form onSubmit={handleSubmit} className="card p-6">
            <label className="label" htmlFor="url">
              URL à analyser
            </label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="relative flex-1">
                <Icon name="link" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                <input
                  id="url"
                  className="input pl-9 font-mono"
                  placeholder="https://exemple.com/chemin?param=1"
                  value={url}
                  onChange={(event) => setUrl(event.target.value)}
                  autoComplete="off"
                  spellCheck={false}
                />
              </div>
              <button type="submit" className="btn-primary sm:w-auto" disabled={loading}>
                {loading ? <Spinner className="h-4 w-4" /> : <Icon name="search" className="h-4 w-4" />}
                Analyser
              </button>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-500">Exemples :</span>
              {EXAMPLES.map((example) => (
                <button
                  key={example.url}
                  type="button"
                  onClick={() => setUrl(example.url)}
                  className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-400 transition hover:border-slate-500 hover:text-slate-100"
                >
                  {example.label}
                </button>
              ))}
            </div>
            {error && (
              <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {error}
              </div>
            )}
          </form>

          {loading && !result && (
            <div className="card flex h-56 items-center justify-center">
              <Spinner className="h-8 w-8" />
            </div>
          )}

          {result && (
            <div className="card overflow-hidden">
              <div className="border-b border-slate-800 p-6">
                <div className="flex flex-wrap items-center gap-3">
                  <Badge tone={toneForUrl(label)} className="!px-3 !py-1 !text-sm">
                    {urlLabel(label)}
                  </Badge>
                  <Badge tone={toneForRisk(result.risk_level)} className="!px-3 !py-1 !text-sm">
                    Risque {riskLabel(result.risk_level)}
                  </Badge>
                  <span className="ml-auto text-xs text-slate-500">
                    Probabilité phishing {percent(result.phishing_proba, 1)}
                  </span>
                </div>
                <p className="mt-3 break-all font-mono text-sm text-slate-300">{result.normalized_url}</p>
                <p className="text-xs text-slate-500">Domaine : {result.normalized_domain || "—"}</p>
                <div className="mt-4">
                  <ConfidenceBar
                    value={result.confidence_score}
                    tone={toneForConfidence(label)}
                    label="Confiance du modèle"
                  />
                </div>
              </div>

              <div className="grid gap-6 p-6 sm:grid-cols-2">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Indicateurs détectés
                  </h3>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {(result.indicators || []).length === 0 ? (
                      <span className="text-sm text-slate-500">Aucun signal de règle particulier.</span>
                    ) : (
                      result.indicators.map((indicator, index) => (
                        <Badge key={index} tone="warning">
                          {indicatorText(indicator)}
                        </Badge>
                      ))
                    )}
                  </div>
                </div>
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Traçabilité du modèle
                  </h3>
                  <dl className="mt-3 space-y-2 text-xs">
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Modèle</dt>
                      <dd className="truncate text-slate-300">{result.model_name}</dd>
                    </div>
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Version</dt>
                      <dd className="text-slate-300">{result.model_version}</dd>
                    </div>
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Dataset</dt>
                      <dd className="text-slate-300">{result.dataset_version || "—"}</dd>
                    </div>
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Run MLflow</dt>
                      <dd className="truncate font-mono text-[11px] text-slate-400">
                        {result.mlflow_run_id?.slice(0, 12) || "—"}
                      </dd>
                    </div>
                  </dl>
                </div>
              </div>

              <p className="border-t border-slate-800 bg-amber-500/5 px-6 py-4 text-xs text-amber-200/80">
                <Icon name="alert" className="mr-1.5 inline h-3.5 w-3.5" />
                {result.disclaimer}
              </p>
            </div>
          )}

          {!result && !loading && (
            <div className="card p-10 text-center">
              <div className="mx-auto mb-3 inline-flex rounded-2xl bg-slate-800/60 p-3 text-slate-500">
                <Icon name="link" className="h-7 w-7" />
              </div>
              <p className="text-sm font-semibold text-slate-200">Aucune analyse pour le moment</p>
              <p className="mt-1 text-sm text-slate-500">
                Collez une URL ci-dessus pour obtenir un verdict PHISHING, À VÉRIFIER ou LÉGITIME.
              </p>
            </div>
          )}
        </div>

        <div className="space-y-6">
          <div className="card p-6">
            <h3 className="text-sm font-semibold text-slate-100">Analyses de la session</h3>
            {history.length === 0 ? (
              <p className="mt-3 text-sm text-slate-500">Vos analyses récentes apparaîtront ici.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {history.map((item) => (
                  <li key={`${item.url}-${item.model_version}`}>
                    <button
                      onClick={() => {
                        setResult(item);
                        setUrl(item.url);
                      }}
                      className="w-full rounded-xl border border-slate-800 bg-slate-950/40 p-3 text-left transition hover:border-slate-700 hover:bg-slate-800/40"
                    >
                      <div className="flex items-center gap-2">
                        <Badge tone={toneForUrl(item.url_label)}>{urlLabel(item.url_label)}</Badge>
                        <span className="ml-auto text-[10px] text-slate-500">
                          {percent(item.confidence_score, 0)}
                        </span>
                      </div>
                      <p className="mt-1.5 truncate font-mono text-[11px] text-slate-400">{item.url}</p>
                      <p className="text-[10px] text-slate-600">{formatDate(item._analyzedAt)}</p>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="card p-6">
            <h3 className="text-sm font-semibold text-slate-100">Comment lire le verdict ?</h3>
            <ul className="mt-3 space-y-3 text-xs text-slate-400">
              <li>
                <Badge tone="phishing">PHISHING</Badge>
                <p className="mt-1">Signaux forts de tentative d'hameçonnage. Ne cliquez pas.</p>
              </li>
              <li>
                <Badge tone="verify">À VÉRIFIER</Badge>
                <p className="mt-1">Signaux ambigus ou confiance limitée : vérifiez la source.</p>
              </li>
              <li>
                <Badge tone="legit">LÉGITIME</Badge>
                <p className="mt-1">
                  Aucun signal de phishing détecté. Cela ne garantit pas une sécurité totale.
                </p>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
