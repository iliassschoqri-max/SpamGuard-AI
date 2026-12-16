import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import EmptyState from "../components/EmptyState.jsx";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { formatDate } from "../lib/format.js";

function refreshBadge() {
  window.dispatchEvent(new Event("notifications:refresh"));
}

export default function Notifications() {
  const [items, setItems] = useState([]);
  const [filter, setFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      setItems(await api.get("/notifications?limit=100"));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function markRead(id) {
    try {
      await api.post(`/notifications/${id}/read`);
      setItems((prev) => prev.map((item) => (item.id === id ? { ...item, is_read: true } : item)));
      refreshBadge();
    } catch (err) {
      setError(err.message);
    }
  }

  async function markAll() {
    setBusy(true);
    try {
      await api.post("/notifications/read-all");
      setItems((prev) => prev.map((item) => ({ ...item, is_read: true })));
      refreshBadge();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const unreadCount = items.filter((item) => !item.is_read).length;
  const visible = filter === "unread" ? items.filter((item) => !item.is_read) : items;

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-2xl font-bold text-slate-100">Notifications</h2>
          <p className="mt-1 text-sm text-slate-400">
            {unreadCount > 0
              ? `${unreadCount} alerte${unreadCount > 1 ? "s" : ""} non lue${unreadCount > 1 ? "s" : ""}.`
              : "Toutes les alertes sont lues."}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary" onClick={load} disabled={loading}>
            <Icon name="refresh" className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Actualiser
          </button>
          <button className="btn-primary" onClick={markAll} disabled={busy || unreadCount === 0}>
            <Icon name="check" className="h-4 w-4" />
            Tout marquer comme lu
          </button>
        </div>
      </div>

      <div className="flex items-center gap-2">
        {[
          { value: "all", label: `Toutes (${items.length})` },
          { value: "unread", label: `Non lues (${unreadCount})` },
        ].map((tab) => (
          <button
            key={tab.value}
            onClick={() => setFilter(tab.value)}
            className={`rounded-xl px-4 py-2 text-sm font-medium transition ${
              filter === tab.value
                ? "bg-slate-800 text-slate-100"
                : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && <div className="card border-rose-500/30 p-4 text-sm text-rose-200">{error}</div>}

      <div className="card overflow-hidden">
        {loading ? (
          <div className="flex h-56 items-center justify-center">
            <Spinner className="h-7 w-7" />
          </div>
        ) : visible.length === 0 ? (
          <EmptyState
            icon="bell"
            title={filter === "unread" ? "Aucune alerte non lue" : "Aucune notification"}
            description={
              filter === "unread"
                ? "Vous êtes à jour. Les nouvelles alertes apparaîtront ici."
                : "Les spams et liens dangereux détectés généreront des alertes ici."
            }
          />
        ) : (
          <ul className="divide-y divide-slate-800/70">
            {visible.map((item) => (
              <li
                key={item.id}
                className={`flex items-start gap-3 px-5 py-4 transition ${
                  item.is_read ? "" : "bg-amber-500/[0.04]"
                }`}
              >
                <span
                  className={`mt-0.5 rounded-lg p-2 ${
                    item.is_read ? "bg-slate-800/70 text-slate-500" : "bg-amber-500/15 text-amber-300"
                  }`}
                >
                  <Icon name="bell" className="h-4 w-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className={`text-sm ${item.is_read ? "text-slate-400" : "font-medium text-slate-200"}`}>
                    {item.notification_text}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                    <span>{formatDate(item.created_at)}</span>
                    {item.message_id && (
                      <Link
                        to={`/messages/${item.message_id}`}
                        className="font-semibold text-brand-300 hover:text-brand-200"
                      >
                        Ouvrir le message →
                      </Link>
                    )}
                  </div>
                </div>
                {!item.is_read && (
                  <button
                    className="shrink-0 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
                    onClick={() => markRead(item.id)}
                  >
                    Marquer lu
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
