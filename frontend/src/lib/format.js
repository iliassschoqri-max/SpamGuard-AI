export function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDateShort(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
}

export function percent(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

export function riskLabel(level) {
  return { LOW: "Faible", MEDIUM: "Moyen", HIGH: "Élevé", UNKNOWN: "Inconnu" }[level] || level || "—";
}

export function urlLabel(label) {
  return (
    {
      PHISHING: "PHISHING",
      LEGITIMATE: "LÉGITIME",
      A_VERIFIER: "À VÉRIFIER",
    }[label] || label || "—"
  );
}

export function sourceLabel(source) {
  return source === "EMAIL" ? "Email" : source === "SMS" ? "SMS" : source || "—";
}

export function indicatorText(indicator) {
  if (!indicator) return "";
  if (typeof indicator === "string") return indicator.replaceAll("_", " ");
  return indicator.label || indicator.code || "";
}
