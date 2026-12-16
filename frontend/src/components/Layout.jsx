import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useTheme } from "../context/ThemeContext.jsx";
import Icon from "./Icon.jsx";

const NAV_ITEMS = [
  { to: "/", label: "Tableau de bord", icon: "dashboard", end: true },
  { to: "/messages", label: "Messages", icon: "mail" },
  { to: "/history", label: "Historique", icon: "history" },
  { to: "/imports", label: "Import de fichiers", icon: "upload" },
  { to: "/links", label: "Analyseur de liens", icon: "link" },
  { to: "/notifications", label: "Notifications", icon: "bell" },
  { to: "/settings", label: "Paramètres", icon: "settings" },
];

function pageTitle(pathname) {
  if (pathname.startsWith("/messages/")) return "Détail du message";
  const match = NAV_ITEMS.find((item) => item.to === pathname);
  return match ? match.label : "SpamGuard AI";
}

function initials(user) {
  const base = user?.full_name?.trim() || user?.email || "?";
  const parts = base.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return base.slice(0, 2).toUpperCase();
}

export default function Layout() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    const load = () => {
      api
        .get("/notifications?unread_only=true&limit=100")
        .then((items) => active && setUnread(Array.isArray(items) ? items.length : 0))
        .catch(() => {});
    };
    load();
    const id = setInterval(load, 15000);
    const onRefresh = () => load();
    window.addEventListener("notifications:refresh", onRefresh);
    window.addEventListener("spamguard:data-refresh", onRefresh);
    return () => {
      active = false;
      clearInterval(id);
      window.removeEventListener("notifications:refresh", onRefresh);
      window.removeEventListener("spamguard:data-refresh", onRefresh);
    };
  }, [location.pathname]);

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="rounded-xl bg-gradient-to-br from-brand-500 to-cyan-500 p-2 text-white shadow-glow">
          <Icon name="shield" className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-bold tracking-tight text-slate-100">SpamGuard AI</p>
          <p className="text-[11px] text-slate-500">v3.2 · NLP + URL</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-2">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}
          >
            <Icon name={item.icon} className="h-[18px] w-[18px]" />
            <span className="flex-1">{item.label}</span>
            {item.to === "/notifications" && unread > 0 && (
              <span className="rounded-full bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">
                {unread}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-800/80 p-3">
        <div className="flex items-center gap-3 rounded-xl px-2 py-2">
          <div className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-brand-500 to-cyan-500 text-xs font-bold text-white">
            {initials(user)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-slate-200">
              {user?.full_name || "Utilisateur"}
            </p>
            <p className="truncate text-[11px] text-slate-500">{user?.email}</p>
          </div>
        </div>
        <button onClick={handleLogout} className="nav-link mt-1 w-full text-rose-300 hover:bg-rose-500/10 hover:text-rose-200">
          <Icon name="logout" className="h-[18px] w-[18px]" />
          Déconnexion
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-slate-800/70 bg-slate-950/70 backdrop-blur lg:block">
        {sidebar}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-950/70" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-slate-800 bg-slate-950">
            <button
              className="absolute right-3 top-3 rounded-lg p-2 text-slate-400 hover:bg-slate-800"
              onClick={() => setMobileOpen(false)}
            >
              <Icon name="close" className="h-5 w-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 border-b border-slate-800/70 bg-slate-950/80 backdrop-blur">
          <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 lg:hidden"
                onClick={() => setMobileOpen(true)}
              >
                <Icon name="menu" className="h-5 w-5" />
              </button>
              <h1 className="text-lg font-semibold text-slate-100">{pageTitle(location.pathname)}</h1>
            </div>
            <div className="flex items-center gap-2">
              <button
                className="rounded-xl p-2.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
                onClick={toggleTheme}
                title={theme === "dark" ? "Activer le mode clair" : "Activer le mode sombre"}
                aria-label={theme === "dark" ? "Activer le mode clair" : "Activer le mode sombre"}
              >
                <Icon name={theme === "dark" ? "sun" : "moon"} className="h-5 w-5" />
              </button>
              <NavLink
                to="/notifications"
                className="relative rounded-xl p-2.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
                title="Notifications"
              >
                <Icon name="bell" className="h-5 w-5" />
                {unread > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
                    {unread > 9 ? "9+" : unread}
                  </span>
                )}
              </NavLink>
              <NavLink to="/settings" className="btn-secondary hidden sm:inline-flex">
                <Icon name="settings" className="h-4 w-4" />
                Paramètres
              </NavLink>
            </div>
          </div>
        </header>

        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

