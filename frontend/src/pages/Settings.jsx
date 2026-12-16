import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client.js";
import Badge, { toneForLabel } from "../components/Badge.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { formatDate, percent } from "../lib/format.js";

function Notice({ tone = "info", children }) {
  const tones = {
    info: "border-brand-500/30 bg-brand-500/10 text-brand-200",
    success: "border-emerald-500/30 bg-emerald-500/10 text-emerald-200",
    error: "border-rose-500/30 bg-rose-500/10 text-rose-200",
    warning: "border-amber-500/30 bg-amber-500/10 text-amber-200",
  };
  return <div className={`rounded-xl border px-4 py-3 text-sm ${tones[tone]}`}>{children}</div>;
}

function MetricGrid({ metrics }) {
  const entries = Object.entries(metrics || {}).filter(([, value]) => typeof value !== "object");
  if (entries.length === 0) return <p className="text-xs text-slate-500">Métriques indisponibles.</p>;
  return (
    <div className="grid grid-cols-2 gap-2">
      {entries.map(([key, value]) => {
        const percentMetric = /f1|precision|recall|accuracy|fpr|auc/i.test(key);
        const latencyMetric = /latency/i.test(key);
        let display = value;
        if (typeof value === "number") {
          if (latencyMetric) display = `${value.toFixed(2)} ms`;
          else if (percentMetric && value <= 1) display = percent(value, 1);
          else display = Number(value.toFixed(3));
        }
        return (
          <div key={key} className="rounded-lg bg-slate-950/50 px-2.5 py-2">
            <p className="truncate text-[10px] uppercase tracking-wide text-slate-500">{key}</p>
            <p className="text-sm font-semibold text-slate-200">{String(display)}</p>
          </div>
        );
      })}
    </div>
  );
}

function ModelCard({ title, description, model }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-slate-200">{title}</p>
          <p className="text-xs text-slate-500">{description}</p>
        </div>
        <Badge tone={model?.stage === "fallback" ? "warning" : "success"}>
          {model?.stage || "champion"}
        </Badge>
      </div>
      <p className="mt-3 truncate text-xs text-slate-400">
        {model?.name} · v{model?.version || "—"}
      </p>
      <div className="mt-3">
        <MetricGrid metrics={model?.metrics} />
      </div>
      <p className="mt-2 truncate font-mono text-[10px] text-slate-600">
        dataset {model?.dataset_version || "—"} · run {(model?.run_id || "—").slice(0, 12)}
      </p>
    </div>
  );
}

export default function Settings() {
  const { user, logout } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  const [gmailStatus, setGmailStatus] = useState(null);
  const [gmailLoading, setGmailLoading] = useState(true);
  const [gmailBusy, setGmailBusy] = useState("");
  const [gmailFeedback, setGmailFeedback] = useState("");
  const [gmailError, setGmailError] = useState("");

  const [smsStatus, setSmsStatus] = useState(null);
  const [smsLoading, setSmsLoading] = useState(true);
  const [smsBusy, setSmsBusy] = useState(false);
  const [smsFeedback, setSmsFeedback] = useState("");
  const [smsError, setSmsError] = useState("");
  const [smsForm, setSmsForm] = useState({
    provider: "mock-gateway",
    gateway_number: "",
    provider_account_ref: "",
    webhook_secret: "",
  });
  const [simForm, setSimForm] = useState({ sender: "+212600000000", content: "" });
  const [simBusy, setSimBusy] = useState(false);
  const [simResult, setSimResult] = useState(null);
  const [simError, setSimError] = useState("");

  const [models, setModels] = useState(null);
  const [modelsLoading, setModelsLoading] = useState(true);
  const [reloading, setReloading] = useState(false);
  const [modelsFeedback, setModelsFeedback] = useState("");
  const [modelsError, setModelsError] = useState("");

  async function loadGmail() {
    setGmailLoading(true);
    setGmailError("");
    try {
      setGmailStatus(await api.get("/gmail/status"));
    } catch (err) {
      setGmailError(err.message);
    } finally {
      setGmailLoading(false);
    }
  }

  async function loadSms() {
    setSmsLoading(true);
    setSmsError("");
    try {
      const status = await api.get("/sms/gateway/status");
      setSmsStatus(status);
      if (status.configured) {
        setSmsForm((prev) => ({
          ...prev,
          provider: status.provider || prev.provider,
          gateway_number: status.gateway_number || prev.gateway_number,
        }));
      }
    } catch (err) {
      setSmsError(err.message);
    } finally {
      setSmsLoading(false);
    }
  }

  async function loadModels() {
    setModelsLoading(true);
    setModelsError("");
    try {
      setModels(await api.get("/model/current"));
    } catch (err) {
      setModelsError(err.message);
    } finally {
      setModelsLoading(false);
    }
  }

  useEffect(() => {
    loadGmail();
    loadSms();
    loadModels();
  }, []);

  useEffect(() => {
    const result = searchParams.get("gmail");
    if (!result) return;
    const messages = {
      connected: { tone: "success", text: "Compte Gmail connecté avec succès." },
      denied: { tone: "warning", text: "La connexion Gmail a été refusée." },
      error: { tone: "error", text: "La connexion Gmail a échoué. Réessayez." },
    };
    const entry = messages[result];
    if (entry) {
      setGmailFeedback(entry.text);
      if (entry.tone === "error") setGmailError(entry.text);
    }
    const next = new URLSearchParams(searchParams);
    next.delete("gmail");
    setSearchParams(next, { replace: true });
    loadGmail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function connectGmail() {
    setGmailBusy("connect");
    setGmailFeedback("");
    setGmailError("");
    try {
      const result = await api.get("/auth/gmail");
      if (result.authorization_url) {
        window.location.href = result.authorization_url;
        return;
      }
      setGmailFeedback(result.message || "Gmail n'est pas configuré sur ce serveur.");
    } catch (err) {
      setGmailError(err.message);
    } finally {
      setGmailBusy("");
    }
  }

  async function syncGmail() {
    setGmailBusy("sync");
    setGmailFeedback("");
    setGmailError("");
    try {
      const result = await api.post("/gmail/sync?max_results=50");
      setGmailFeedback(
        `Synchronisation terminée : ${result.synced} message(s) lus, ${result.new_messages} nouveau(x).`
      );
      await loadGmail();
    } catch (err) {
      setGmailError(err.message);
    } finally {
      setGmailBusy("");
    }
  }

  async function disconnectGmail() {
    if (!window.confirm("Déconnecter ce compte Gmail ?")) return;
    setGmailBusy("disconnect");
    setGmailFeedback("");
    setGmailError("");
    try {
      await api.post("/gmail/disconnect");
      setGmailFeedback("Compte Gmail déconnecté.");
      await loadGmail();
    } catch (err) {
      setGmailError(err.message);
    } finally {
      setGmailBusy("");
    }
  }

  async function saveSms(event) {
    event.preventDefault();
    setSmsBusy(true);
    setSmsFeedback("");
    setSmsError("");
    try {
      await api.post("/sms/gateway/configure", {
        provider: smsForm.provider,
        gateway_number: smsForm.gateway_number,
        provider_account_ref: smsForm.provider_account_ref,
        webhook_secret: smsForm.webhook_secret,
      });
      setSmsFeedback("Configuration SMS Gateway enregistrée.");
      setSmsForm((prev) => ({ ...prev, webhook_secret: "" }));
      await loadSms();
    } catch (err) {
      setSmsError(err.message);
    } finally {
      setSmsBusy(false);
    }
  }

  async function disconnectSms() {
    if (!window.confirm("Désactiver le webhook SMS Gateway ?")) return;
    setSmsBusy(true);
    setSmsError("");
    setSmsFeedback("");
    try {
      await api.del("/sms/gateway/disconnect");
      setSmsFeedback("Webhook SMS désactivé.");
      await loadSms();
    } catch (err) {
      setSmsError(err.message);
    } finally {
      setSmsBusy(false);
    }
  }

  async function copyWebhook() {
    if (!smsStatus?.webhook_url) return;
    try {
      await navigator.clipboard.writeText(smsStatus.webhook_url);
      setSmsFeedback("URL du webhook copiée.");
    } catch {
      setSmsError("Impossible de copier automatiquement. Sélectionnez l'URL manuellement.");
    }
  }

  async function simulateSms(event) {
    event.preventDefault();
    if (!simForm.content.trim()) {
      setSimError("Saisissez le contenu du SMS.");
      return;
    }
    setSimBusy(true);
    setSimError("");
    setSimResult(null);
    try {
      setSimResult(await api.post("/sms/gateway/simulate", simForm));
    } catch (err) {
      setSimError(err.message);
    } finally {
      setSimBusy(false);
    }
  }

  async function reloadModels() {
    setReloading(true);
    setModelsFeedback("");
    setModelsError("");
    try {
      await api.post("/model/reload");
      setModelsFeedback("Modèles champions rechargés depuis les artefacts.");
      await loadModels();
    } catch (err) {
      setModelsError(err.message);
    } finally {
      setReloading(false);
    }
  }

  const gmail = gmailStatus;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Paramètres</h2>
        <p className="mt-1 text-sm text-slate-400">
          Gestion du compte, connexions Gmail et SMS Gateway, modèles actifs.
        </p>
      </div>

      <div className="card flex flex-col gap-4 p-6 sm:flex-row sm:items-center">
        <div className="grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-cyan-500 text-lg font-bold text-white">
          {(user?.full_name || user?.email || "?").slice(0, 2).toUpperCase()}
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-lg font-semibold text-slate-100">{user?.full_name || "Utilisateur"}</p>
          <p className="text-sm text-slate-400">{user?.email}</p>
          <p className="text-xs text-slate-500">Compte créé le {formatDate(user?.created_at)}</p>
        </div>
        <button className="btn-secondary text-rose-300" onClick={logout}>
          <Icon name="logout" className="h-4 w-4" />
          Se déconnecter
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="rounded-xl bg-cyan-500/10 p-2.5 text-cyan-300">
                <Icon name="mail" className="h-5 w-5" />
              </span>
              <div>
                <h3 className="text-sm font-semibold text-slate-100">Connexion Gmail</h3>
                <p className="text-xs text-slate-500">Lecture OAuth 2.0 · actions manuelles</p>
              </div>
            </div>
            {!gmailLoading && gmail && (
              <Badge tone={gmail.connected ? "success" : gmail.configured ? "warning" : "neutral"}>
                {gmail.connected ? "Connecté" : gmail.configured ? "Non connecté" : "Non configuré"}
              </Badge>
            )}
          </div>

          <div className="mt-4 space-y-3">
            {gmailFeedback && <Notice tone="success">{gmailFeedback}</Notice>}
            {gmailError && <Notice tone="error">{gmailError}</Notice>}

            {gmailLoading ? (
              <div className="flex h-28 items-center justify-center">
                <Spinner className="h-6 w-6" />
              </div>
            ) : !gmail?.configured ? (
              <>
                <Notice tone="warning">
                  L'intégration Gmail n'est pas configurée sur le serveur. Renseignez{" "}
                  <code className="text-amber-100">GMAIL_CLIENT_ID</code>,{" "}
                  <code className="text-amber-100">GMAIL_CLIENT_SECRET</code> et{" "}
                  <code className="text-amber-100">GMAIL_REDIRECT_URI</code> dans le fichier{" "}
                  <code className="text-amber-100">.env</code> du backend.
                </Notice>
                <p className="text-xs text-slate-500">
                  Les imports de fichiers et la simulation SMS restent disponibles sans Gmail.
                </p>
              </>
            ) : gmail.connected ? (
              <>
                <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4 text-sm">
                  <p className="text-slate-200">{gmail.gmail_address || "Compte Gmail"}</p>
                  {gmail.watch_expiration && (
                    <p className="mt-1 text-xs text-slate-500">
                      Surveillance jusqu'au {formatDate(gmail.watch_expiration)}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button className="btn-primary" onClick={syncGmail} disabled={!!gmailBusy}>
                    {gmailBusy === "sync" ? <Spinner className="h-4 w-4" /> : <Icon name="refresh" className="h-4 w-4" />}
                    Synchroniser
                  </button>
                  <button className="btn-secondary text-rose-300" onClick={disconnectGmail} disabled={!!gmailBusy}>
                    <Icon name="trash" className="h-4 w-4" />
                    Déconnecter
                  </button>
                </div>
                <p className="text-xs text-slate-500">
                  Les emails sont analysés à la synchronisation. Aucune action (archivage, spam,
                  suppression) n'est appliquée automatiquement.
                </p>
              </>
            ) : (
              <>
                <p className="text-sm text-slate-400">
                  Autorisez SpamGuard AI à lire votre boîte Gmail pour analyser les emails entrants.
                </p>
                <button className="btn-primary" onClick={connectGmail} disabled={gmailBusy === "connect"}>
                  {gmailBusy === "connect" ? <Spinner className="h-4 w-4" /> : <Icon name="external" className="h-4 w-4" />}
                  Connecter Gmail
                </button>
              </>
            )}
          </div>
        </div>

        <div className="card p-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="rounded-xl bg-violet-500/10 p-2.5 text-violet-300">
                <Icon name="message" className="h-5 w-5" />
              </span>
              <div>
                <h3 className="text-sm font-semibold text-slate-100">SMS Gateway</h3>
                <p className="text-xs text-slate-500">Webhook entrant · signature HMAC</p>
              </div>
            </div>
            {!smsLoading && smsStatus && (
              <Badge tone={smsStatus.active ? "success" : smsStatus.configured ? "warning" : "neutral"}>
                {smsStatus.active ? "Actif" : smsStatus.configured ? "Inactif" : "Non configuré"}
              </Badge>
            )}
          </div>

          {smsLoading ? (
            <div className="mt-4 flex h-28 items-center justify-center">
              <Spinner className="h-6 w-6" />
            </div>
          ) : (
            <form onSubmit={saveSms} className="mt-4 space-y-3">
              {smsFeedback && <Notice tone="success">{smsFeedback}</Notice>}
              {smsError && <Notice tone="error">{smsError}</Notice>}

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="label">Fournisseur</label>
                  <input
                    className="input"
                    value={smsForm.provider}
                    onChange={(event) => setSmsForm({ ...smsForm, provider: event.target.value })}
                    placeholder="mock-gateway"
                  />
                </div>
                <div>
                  <label className="label">Numéro Gateway</label>
                  <input
                    className="input"
                    required
                    minLength={3}
                    value={smsForm.gateway_number}
                    onChange={(event) => setSmsForm({ ...smsForm, gateway_number: event.target.value })}
                    placeholder="+212600000001"
                  />
                </div>
              </div>
              <div>
                <label className="label">Référence compte fournisseur</label>
                <input
                  className="input"
                  value={smsForm.provider_account_ref}
                  onChange={(event) => setSmsForm({ ...smsForm, provider_account_ref: event.target.value })}
                  placeholder="Optionnel"
                />
              </div>
              <div>
                <label className="label">Secret du webhook</label>
                <input
                  className="input"
                  type="password"
                  value={smsForm.webhook_secret}
                  onChange={(event) => setSmsForm({ ...smsForm, webhook_secret: event.target.value })}
                  placeholder="Laisser vide pour conserver / utiliser le secret serveur"
                />
              </div>

              {smsStatus?.webhook_url && (
                <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                    URL du webhook à configurer chez le fournisseur
                  </p>
                  <div className="mt-1 flex items-center gap-2">
                    <code className="min-w-0 flex-1 truncate text-xs text-slate-300">
                      {smsStatus.webhook_url}
                    </code>
                    <button type="button" className="btn-secondary !px-2.5 !py-1.5 text-xs" onClick={copyWebhook}>
                      Copier
                    </button>
                  </div>
                  <p className="mt-2 text-[11px] text-slate-500">
                    Signature attendue : en-tête <code className="text-slate-400">x-spamguard-signature</code>{" "}
                    (HMAC SHA-256 hexadécimal du corps brut).
                  </p>
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <button type="submit" className="btn-primary" disabled={smsBusy}>
                  {smsBusy ? <Spinner className="h-4 w-4" /> : <Icon name="check" className="h-4 w-4" />}
                  Enregistrer
                </button>
                {smsStatus?.configured && (
                  <button type="button" className="btn-secondary text-rose-300" onClick={disconnectSms} disabled={smsBusy}>
                    <Icon name="trash" className="h-4 w-4" />
                    Désactiver
                  </button>
                )}
              </div>
            </form>
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-emerald-500/10 p-2.5 text-emerald-300">
              <Icon name="message" className="h-5 w-5" />
            </span>
            <div>
              <h3 className="text-sm font-semibold text-slate-100">Simuler un SMS</h3>
              <p className="text-xs text-slate-500">Test hors-ligne, clairement identifié comme simulé</p>
            </div>
          </div>

          <form onSubmit={simulateSms} className="mt-4 space-y-3">
            {simError && <Notice tone="error">{simError}</Notice>}
            <div>
              <label className="label">Expéditeur</label>
              <input
                className="input"
                value={simForm.sender}
                onChange={(event) => setSimForm({ ...simForm, sender: event.target.value })}
                placeholder="+212600000000"
              />
            </div>
            <div>
              <label className="label">Contenu du SMS</label>
              <textarea
                className="input min-h-[96px] resize-y"
                value={simForm.content}
                onChange={(event) => setSimForm({ ...simForm, content: event.target.value })}
                placeholder="Félicitations ! Vous avez gagné un iPhone, cliquez ici : http://exemple.xyz"
              />
            </div>
            <button type="submit" className="btn-primary" disabled={simBusy}>
              {simBusy ? <Spinner className="h-4 w-4" /> : <Icon name="brain" className="h-4 w-4" />}
              Analyser le SMS
            </button>
          </form>

          {simResult && (
            <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/40 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={toneForLabel(simResult.classification?.prediction)}>
                  {simResult.classification?.prediction || "—"}
                </Badge>
                <span className="text-xs text-slate-500">
                  Confiance {percent(simResult.classification?.confidence_score, 1)}
                </span>
                <Badge tone="neutral">SIMULÉ</Badge>
              </div>
              <p className="mt-2 text-xs text-slate-400">
                {(simResult.links || []).length} lien(s) analysé(s). Message #{simResult.id} enregistré.
              </p>
              <Link to={`/messages/${simResult.id}`} className="mt-2 inline-block text-xs font-semibold text-brand-300 hover:text-brand-200">
                Ouvrir le message →
              </Link>
            </div>
          )}
        </div>

        <div className="card p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <span className="rounded-xl bg-brand-500/10 p-2.5 text-brand-300">
                <Icon name="brain" className="h-5 w-5" />
              </span>
              <div>
                <h3 className="text-sm font-semibold text-slate-100">Modèles actifs</h3>
                <p className="text-xs text-slate-500">Champions chargés depuis les artefacts</p>
              </div>
            </div>
            <button className="btn-secondary !px-3 !py-1.5" onClick={reloadModels} disabled={reloading}>
              <Icon name="refresh" className={`h-4 w-4 ${reloading ? "animate-spin" : ""}`} />
              Recharger
            </button>
          </div>

          <div className="mt-4 space-y-3">
            {modelsFeedback && <Notice tone="success">{modelsFeedback}</Notice>}
            {modelsError && <Notice tone="error">{modelsError}</Notice>}
            {modelsLoading ? (
              <div className="flex h-40 items-center justify-center">
                <Spinner className="h-6 w-6" />
              </div>
            ) : (
              <>
                <ModelCard title="Classifieur NLP" description="SPAM / HAM" model={models?.nlp} />
                <ModelCard title="Classifieur URL" description="PHISHING / LÉGITIME / À VÉRIFIER" model={models?.url} />
                <p className="text-[11px] text-slate-500">
                  Les modèles sont aussi exposés via <code className="text-slate-400">GET /api/model/current</code>.
                  Rechargez après un nouvel entraînement pour prendre en compte le champion.
                </p>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
