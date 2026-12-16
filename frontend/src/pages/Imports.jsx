import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import Badge from "../components/Badge.jsx";
import EmptyState from "../components/EmptyState.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { formatDate } from "../lib/format.js";

const STATUS = {
  pending: { tone: "neutral", label: "En attente" },
  running: { tone: "brand", label: "Analyse en cours" },
  completed: { tone: "success", label: "Terminé" },
  failed: { tone: "danger", label: "Échec" },
};

export default function Imports() {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [channel, setChannel] = useState("SMS");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(null);

  async function loadJobs(silent = false) {
    if (!silent) setLoading(true);
    try {
      setJobs(await api.get("/messages/imports?limit=50"));
    } catch (err) {
      if (!silent) setError(err.message);
    } finally {
      if (!silent) setLoading(false);
    }
  }

  useEffect(() => {
    loadJobs();
  }, []);

  const hasActive = jobs.some((job) => job.status === "pending" || job.status === "running");
  useEffect(() => {
    if (!hasActive) return;
    const timer = setInterval(() => loadJobs(true), 3000);
    return () => clearInterval(timer);
  }, [hasActive]);

  function pickFile(nextFile) {
    setError("");
    setFeedback("");
    if (!nextFile) return;
    const extension = nextFile.name.split(".").pop()?.toLowerCase();
    if (!["csv", "json", "txt"].includes(extension)) {
      setError("Format non supporté. Utilisez un fichier CSV, JSON ou TXT.");
      return;
    }
    setFile(nextFile);
  }

  function onDrop(event) {
    event.preventDefault();
    setDragging(false);
    pickFile(event.dataTransfer.files?.[0]);
  }

  async function handleUpload(event) {
    event.preventDefault();
    if (!file) {
      setError("Sélectionnez un fichier à importer.");
      return;
    }
    setUploading(true);
    setError("");
    setFeedback("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("channel", channel);
      const job = await api.upload("/messages/import", formData);
      setFeedback(`Import #${job.id} créé : analyse en arrière-plan lancée.`);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      await loadJobs(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Import de fichiers</h2>
        <p className="mt-1 text-sm text-slate-400">
          Importez un lot de messages (CSV, JSON ou TXT) pour une analyse NLP et URL en arrière-plan.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <form onSubmit={handleUpload} className="card space-y-4 p-6 lg:col-span-2">
          <div>
            <label className="label">Canal par défaut</label>
            <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950/50 p-1">
              {["SMS", "EMAIL"].map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setChannel(option)}
                  className={`rounded-lg px-5 py-1.5 text-sm font-medium transition ${
                    channel === option ? "bg-brand-600 text-white" : "text-slate-400 hover:text-slate-100"
                  }`}
                >
                  {option}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              Une colonne <code className="text-slate-400">source_type</code> /{" "}
              <code className="text-slate-400">canal</code> dans le fichier a priorité.
            </p>
          </div>

          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed px-4 py-10 text-center transition ${
              dragging
                ? "border-brand-500 bg-brand-500/10"
                : "border-slate-700 bg-slate-950/40 hover:border-slate-600"
            }`}
          >
            <div className="mx-auto mb-3 inline-flex rounded-xl bg-slate-800/70 p-3 text-slate-400">
              <Icon name="upload" className="h-6 w-6" />
            </div>
            {file ? (
              <>
                <p className="text-sm font-semibold text-slate-200">{file.name}</p>
                <p className="text-xs text-slate-500">{(file.size / 1024).toFixed(1)} Ko · cliquer pour changer</p>
              </>
            ) : (
              <>
                <p className="text-sm font-semibold text-slate-200">Déposez un fichier ici</p>
                <p className="text-xs text-slate-500">ou cliquez pour parcourir · CSV, JSON, TXT · max 10 Mo</p>
              </>
            )}
            <input
              ref={inputRef}
              type="file"
              accept=".csv,.json,.txt"
              className="hidden"
              onChange={(event) => pickFile(event.target.files?.[0])}
            />
          </div>

          {error && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
              {error}
            </div>
          )}
          {feedback && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
              {feedback}
            </div>
          )}

          <button type="submit" className="btn-primary w-full" disabled={uploading || !file}>
            {uploading ? <Spinner className="h-4 w-4" /> : <Icon name="upload" className="h-4 w-4" />}
            Lancer l'import
          </button>

          <details className="rounded-xl border border-slate-800 bg-slate-950/40 p-3 text-xs text-slate-400">
            <summary className="cursor-pointer font-semibold text-slate-300">Formats attendus</summary>
            <div className="mt-2 space-y-2">
              <p>
                <strong className="text-slate-300">CSV</strong> : colonnes{" "}
                <code>content</code> (ou text/message), <code>sender</code>, <code>subject</code>,{" "}
                <code>received_at</code>, <code>source_type</code>.
              </p>
              <p>
                <strong className="text-slate-300">JSON</strong> : tableau d'objets, ou objet avec une clé{" "}
                <code>messages</code>.
              </p>
              <p>
                <strong className="text-slate-300">TXT</strong> : un message par ligne.
              </p>
              <p>Encodage UTF-8 requis. Les doublons sont ignorés automatiquement.</p>
            </div>
          </details>
        </form>

        <div className="card overflow-hidden lg:col-span-3">
          <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
            <h3 className="text-sm font-semibold text-slate-100">Imports récents</h3>
            <button className="btn-secondary !px-3 !py-1.5" onClick={() => loadJobs()} disabled={loading}>
              <Icon name="refresh" className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Actualiser
            </button>
          </div>

          {loading ? (
            <div className="flex h-56 items-center justify-center">
              <Spinner className="h-7 w-7" />
            </div>
          ) : jobs.length === 0 ? (
            <EmptyState
              icon="upload"
              title="Aucun import"
              description="Votre premier fichier importé apparaîtra ici avec son rapport détaillé."
            />
          ) : (
            <ul className="divide-y divide-slate-800/70">
              {jobs.map((job) => {
                const status = STATUS[job.status] || STATUS.pending;
                const isOpen = expanded === job.id;
                const report = Array.isArray(job.report) ? job.report : [];
                return (
                  <li key={job.id} className="px-5 py-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-200">
                        #{job.id} · {job.filename}
                      </span>
                      <Badge tone={status.tone}>{status.label}</Badge>
                      <Badge tone="neutral">{job.format.toUpperCase()}</Badge>
                      <span className="ml-auto text-xs text-slate-500">{formatDate(job.created_at)}</span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
                      <span>
                        Lignes : <strong className="text-slate-300">{job.total_lines}</strong>
                      </span>
                      <span>
                        Analysées : <strong className="text-emerald-300">{job.valid_lines}</strong>
                      </span>
                      <span>
                        Rejetées : <strong className="text-amber-300">{job.rejected_lines}</strong>
                      </span>
                      <span>
                        Doublons : <strong className="text-slate-300">{job.duplicates}</strong>
                      </span>
                      {job.completed_at && <span>Terminé {formatDate(job.completed_at)}</span>}
                    </div>
                    {(job.status === "pending" || job.status === "running") && (
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                        <div
                          className="h-full rounded-full bg-brand-500 transition-all"
                          style={{
                            width: `${
                              job.total_lines
                                ? Math.min(
                                    100,
                                    ((job.valid_lines + job.duplicates + job.rejected_lines) / job.total_lines) * 100
                                  )
                                : 5
                            }%`,
                          }}
                        />
                      </div>
                    )}
                    <div className="mt-2 flex flex-wrap gap-3 text-xs">
                      {job.status === "completed" && job.valid_lines > 0 && (
                        <Link
                          to={`/messages?import_id=${job.id}`}
                          className="font-semibold text-brand-300 hover:text-brand-200"
                        >
                          Voir les messages importés →
                        </Link>
                      )}
                      {report.length > 0 && (
                        <button
                          className="font-semibold text-slate-400 hover:text-slate-200"
                          onClick={() => setExpanded(isOpen ? null : job.id)}
                        >
                          {isOpen ? "Masquer" : "Afficher"} le rapport ({report.length})
                        </button>
                      )}
                    </div>
                    {isOpen && (
                      <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">
                        {report.map((entry, index) => (
                          <li key={index}>
                            {typeof entry === "string"
                              ? entry
                              : `Ligne ${entry.line ?? "?"} — ${entry.reason || entry.error || JSON.stringify(entry)}`}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
