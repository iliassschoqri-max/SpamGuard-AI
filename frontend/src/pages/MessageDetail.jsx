import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client.js";
import Badge, { toneForLabel, toneForRisk, toneForUrl } from "../components/Badge.jsx";
import ConfidenceBar from "../components/ConfidenceBar.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import {
  formatDate,
  indicatorText,
  percent,
  riskLabel,
  urlLabel,
} from "../lib/format.js";

const ACTIONS = [
  { action: "archive", label: "Archiver", icon: "archive" },
  { action: "spam", label: "Spam", icon: "alert" },
  { action: "inbox", label: "Inbox", icon: "inbox" },
  { action: "trash", label: "Corbeille", icon: "trash", danger: true },
];

export default function MessageDetail() {
  const { id } = useParams();
  const [message, setMessage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [actionLoading, setActionLoading] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      setMessage(await api.get(`/messages/${id}`));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  async function runAction(action) {
    if (action === "trash" && !window.confirm("Déplacer cet email vers la corbeille Gmail ?")) return;
    setActionLoading(action);
    setFeedback("");
    try {
      const result = await api.post(`/messages/${id}/actions`, { action });
      setFeedback(
        result.apply === "gmail"
          ? "Action synchronisée avec Gmail."
          : "Statut mis à jour localement."
      );
      if (action === "read" || action === "unread") {
        setMessage((prev) => ({ ...prev, is_read: action === "read" }));
      }
    } catch (err) {
      setFeedback(err.message);
    } finally {
      setActionLoading("");
    }
  }

  if (loading) {
    return (
      <div className="flex h-72 items-center justify-center">
        <Spinner className="h-8 w-8" />
      </div>
    );
  }

  if (error || !message) {
    return (
      <div className="card p-6">
        <p className="text-sm text-rose-200">{error || "Message introuvable."}</p>
        <Link to="/messages" className="btn-secondary mt-4">
          Retour aux messages
        </Link>
      </div>
    );
  }

  const classification = message.classification;
  const prediction = classification?.prediction;
  const links = message.links || [];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <Link to="/messages" className="inline-flex items-center gap-2 text-sm text-slate-400 hover:text-slate-100">
          <Icon name="history" className="h-4 w-4 rotate-180" />
          Retour aux messages
        </Link>
        <button className="btn-secondary" onClick={load}>
          <Icon name="refresh" className="h-4 w-4" />
          Recharger
        </button>
      </div>

      {feedback && (
        <div className="rounded-xl border border-brand-500/30 bg-brand-500/10 px-4 py-3 text-sm text-brand-200">
          {feedback}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="card p-6">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={message.source_type === "EMAIL" ? "email" : "sms"}>{message.source_type}</Badge>
              <Badge tone={toneForLabel(prediction)}>{prediction || "—"}</Badge>
              {classification && <span className="text-xs text-slate-500">Confiance {percent(classification.confidence_score, 1)}</span>}
            </div>
            <h2 className="mt-3 text-xl font-bold text-slate-100">
              {message.subject || "(Sans objet)"}
            </h2>
            <div className="mt-2 grid gap-1 text-sm text-slate-400 sm:grid-cols-2">
              <p>
                <span className="text-slate-500">Expéditeur :</span> {message.sender || "—"}
              </p>
              <p>
                <span className="text-slate-500">Destinataire :</span> {message.recipient || "—"}
              </p>
              <p>
                <span className="text-slate-500">Reçu le :</span> {formatDate(message.received_at)}
              </p>
              {message.import_id && (
                <p>
                  <span className="text-slate-500">Import :</span> #{message.import_id}
                </p>
              )}
            </div>
            <div className="mt-5 whitespace-pre-wrap break-words rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-sm leading-relaxed text-slate-200">
              {message.content || "(Message vide)"}
            </div>

            <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-800 pt-4">
              <button
                className="btn-secondary"
                onClick={() => runAction(message.is_read ? "unread" : "read")}
                disabled={!!actionLoading}
              >
                <Icon name="check" className="h-4 w-4" />
                Marquer {message.is_read ? "non lu" : "lu"}
              </button>
              {message.source_type === "EMAIL" &&
                ACTIONS.map((item) => (
                  <button
                    key={item.action}
                    className={item.danger ? "btn-secondary text-rose-300" : "btn-secondary"}
                    onClick={() => runAction(item.action)}
                    disabled={!!actionLoading}
                  >
                    <Icon name={item.icon} className="h-4 w-4" />
                    {item.label}
                  </button>
                ))}
            </div>
            <p className="mt-2 text-[11px] text-slate-500">
              Les actions ne sont jamais exécutées automatiquement : elles nécessitent votre clic et une
              connexion Gmail active pour les emails.
            </p>
          </div>
        </div>

        <div className="space-y-6">
          <div className="card p-6">
            <h3 className="text-sm font-semibold text-slate-100">Classification NLP</h3>
            {classification ? (
              <>
                <div className="mt-4 flex items-center justify-between">
                  <Badge tone={toneForLabel(prediction)} className="!text-sm">
                    {prediction}
                  </Badge>
                  <span className="text-xs text-slate-500">{percent(classification.confidence_score, 1)}</span>
                </div>
                <div className="mt-3">
                  <ConfidenceBar
                    value={classification.confidence_score}
                    tone={prediction === "SPAM" ? "spam" : "ham"}
                  />
                </div>
                <div className="mt-4 flex flex-wrap gap-1.5">
                  {(classification.indicators || []).length === 0 ? (
                    <span className="text-xs text-slate-500">Aucun indicateur particulier.</span>
                  ) : (
                    classification.indicators.map((indicator, index) => (
                      <Badge key={index} tone="neutral">
                        {indicatorText(indicator)}
                      </Badge>
                    ))
                  )}
                </div>
                <dl className="mt-5 space-y-2 border-t border-slate-800 pt-4 text-xs">
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Modèle</dt>
                    <dd className="text-slate-300">{classification.model_name}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Version</dt>
                    <dd className="text-slate-300">{classification.model_version}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Dataset</dt>
                    <dd className="text-slate-300">{classification.dataset_version || "—"}</dd>
                  </div>
                </dl>
              </>
            ) : (
              <p className="mt-3 text-sm text-slate-500">Non classifié.</p>
            )}
          </div>

          <div className="card p-6">
            <h3 className="text-sm font-semibold text-slate-100">Vérification complémentaire</h3>
            <p className="mt-2 text-xs text-slate-500">
              Le verdict du lien est indépendant de celui du message. Aucun lien n'est ouvert.
            </p>
          </div>
        </div>
      </div>

      <div className="card p-6">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-100">
            Liens extraits ({links.length})
          </h3>
        </div>
        {links.length === 0 ? (
          <p className="text-sm text-slate-500">Aucun lien détecté dans ce message.</p>
        ) : (
          <div className="space-y-3">
            {links.map((link) => {
              const prediction = link.prediction;
              const label = prediction?.predicted_label;
              return (
                <div key={link.id} className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={toneForUrl(label)}>{urlLabel(label)}</Badge>
                    <Badge tone={toneForRisk(link.risk_level)}>Risque {riskLabel(link.risk_level)}</Badge>
                    {prediction && (
                      <span className="text-xs text-slate-500">
                        Confiance {percent(prediction.confidence_score, 1)}
                      </span>
                    )}
                  </div>
                  <p className="mt-2 break-all font-mono text-xs text-slate-300">{link.original_url}</p>
                  <p className="text-[11px] text-slate-500">Domaine : {link.normalized_domain || "—"}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(link.indicators || []).map((indicator, index) => (
                      <Badge key={index} tone="neutral">
                        {indicatorText(indicator)}
                      </Badge>
                    ))}
                    {(link.indicators || []).length === 0 && (
                      <span className="text-[11px] text-slate-500">Aucun indicateur de règle.</span>
                    )}
                  </div>
                  {prediction && (
                    <p className="mt-2 text-[10px] text-slate-600">
                      {prediction.model_name} · v{prediction.model_version}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
        <p className="mt-4 text-[11px] text-slate-500">
          Une classification LÉGITIME indique seulement l'absence de signal de phishing détecté ; elle ne
          garantit pas que le lien est totalement sécurisé.
        </p>
      </div>
    </div>
  );
}
