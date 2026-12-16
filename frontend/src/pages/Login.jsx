import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import Icon from "../components/Icon.jsx";
import Spinner from "../components/Spinner.jsx";
import { useAuth } from "../context/AuthContext.jsx";

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(form.email, form.password);
      navigate(location.state?.from || "/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between overflow-hidden border-r border-slate-800 bg-slate-950/60 p-12 lg:flex">
        <div className="absolute -left-20 top-10 h-72 w-72 rounded-full bg-brand-600/20 blur-3xl" />
        <div className="absolute bottom-0 right-0 h-72 w-72 rounded-full bg-cyan-500/10 blur-3xl" />
        <div className="relative">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-gradient-to-br from-brand-500 to-cyan-500 p-2.5 text-white shadow-glow">
              <Icon name="shield" className="h-6 w-6" />
            </div>
            <span className="text-lg font-bold text-slate-100">SpamGuard AI</span>
          </div>
          <h1 className="mt-16 max-w-md text-4xl font-bold leading-tight text-slate-100">
            Détectez les spams et les liens de phishing, en toute clarté.
          </h1>
          <p className="mt-4 max-w-md text-slate-400">
            Analyse des emails Gmail et des SMS via SMS Gateway, classification NLP et évaluation
            indépendante des URL par Machine Learning.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-slate-300">
            {[
              "Deux verdicts distincts : message et lien",
              "Modèles NLP et URL traçables (MLflow / DVC)",
              "Aucune action automatique sur vos messages",
            ].map((item) => (
              <li key={item} className="flex items-center gap-3">
                <span className="rounded-full bg-emerald-500/15 p-1 text-emerald-300">
                  <Icon name="check" className="h-3.5 w-3.5" />
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-slate-600">
          Module DAAI · Projet académique · v3.2
        </p>
      </div>

      <div className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <div className="inline-flex items-center gap-3">
              <div className="rounded-xl bg-gradient-to-br from-brand-500 to-cyan-500 p-2 text-white">
                <Icon name="shield" className="h-5 w-5" />
              </div>
              <span className="text-lg font-bold text-slate-100">SpamGuard AI</span>
            </div>
          </div>

          <h2 className="text-2xl font-bold text-slate-100">Connexion</h2>
          <p className="mt-1 text-sm text-slate-400">Accédez à votre tableau de bord.</p>

          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            {error && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                {error}
              </div>
            )}
            <div>
              <label className="label" htmlFor="email">
                Adresse email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                className="input"
                placeholder="vous@exemple.com"
                value={form.email}
                onChange={(event) => setForm({ ...form, email: event.target.value })}
              />
            </div>
            <div>
              <label className="label" htmlFor="password">
                Mot de passe
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                className="input"
                placeholder="••••••••"
                value={form.password}
                onChange={(event) => setForm({ ...form, password: event.target.value })}
              />
            </div>
            <button type="submit" disabled={loading} className="btn-primary w-full">
              {loading ? <Spinner className="h-4 w-4" /> : <Icon name="logout" className="h-4 w-4 rotate-180" />}
              Se connecter
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-400">
            Pas encore de compte ?{" "}
            <Link to="/register" className="font-semibold text-brand-300 hover:text-brand-200">
              Créer un compte
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
