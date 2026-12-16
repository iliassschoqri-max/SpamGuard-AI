import { Link } from "react-router-dom";
import Icon from "../components/Icon.jsx";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 text-center">
      <div className="rounded-2xl bg-slate-800/60 p-4 text-slate-500">
        <Icon name="search" className="h-8 w-8" />
      </div>
      <h1 className="text-3xl font-bold text-slate-100">Page introuvable</h1>
      <p className="max-w-sm text-sm text-slate-400">
        La page demandée n'existe pas ou a été déplacée.
      </p>
      <Link to="/" className="btn-primary">
        Retour au tableau de bord
      </Link>
    </div>
  );
}
