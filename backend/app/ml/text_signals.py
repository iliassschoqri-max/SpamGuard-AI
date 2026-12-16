"""Lightweight, explainable text signals used alongside the NLP model.

These indicators do not decide the label; they explain *why* a message may look
suspicious and remain useful when the ML model is uncertain.
"""
from __future__ import annotations

import re

SIGNAL_PATTERNS: dict[str, list[str]] = {
    "urgency": [r"\burgent\b", r"\bimmediat", r"\bmaintenant\b", r"\bnow\b", r"\bexpire", r"\bdernier\s+avis"],
    "money": [r"\bgagne", r"\bprix", r"\brembours", r"\b€", r"\$", r"\bmad\b", r"\bdirham", r"\bargent"],
    "credential_request": [r"\bmot\s+de\s+passe", r"\bpassword\b", r"\bcode\s+pin\b", r"\bidentifiant", r"\blogin\b", r"\bverify\b"],
    "contains_link": [r"https?://", r"\bwww\.", r"\b[a-z0-9-]+\.(com|net|ma|info|xyz|top)\b"],
    "prize": [r"\bfélicit", r"\bfelicit", r"\bwinner", r"\bgagn", r"\bprize", r"\bconcours", r"\bcadeau"],
    "threat": [r"\bsuspend", r"\bbloqu", r"\bferm", r"\bsupprim", r"\bblocked", r"\bclosed", r"\bpenal"],
    "short_link": [r"\bbit\.ly\b", r"\btinyurl\b", r"\bgoo\.gl\b", r"\bt\.co\b", r"\bcutt\.ly\b"],
    "phone_request": [r"\bappelez", r"\bappel", r"\bnuméro", r"\bcall\s+now\b"],
    "database_marketing": [r"\bpromo", r"\bsolde", r"\b-?\d+\s?%", r"\boffre", r"\bpub\b", r"\babonnez"],
}

SIGNAL_LABELS = {
    "urgency": "Ton urgent",
    "money": "Référence à l'argent",
    "credential_request": "Demande d'identifiants",
    "contains_link": "Contient un lien",
    "prize": "Promesse de gain / cadeau",
    "threat": "Menace (suspension, blocage)",
    "short_link": "Lien raccourci",
    "phone_request": "Demande d'appel téléphonique",
    "database_marketing": "Contenu marketing",
}


def text_signals(text: str) -> list[str]:
    lowered = (text or "").lower()
    found: list[str] = []
    for code, patterns in SIGNAL_PATTERNS.items():
        if any(re.search(pattern, lowered) for pattern in patterns):
            found.append(code)
    return found


def signals_with_labels(text: str) -> list[dict[str, str]]:
    return [{"code": c, "label": SIGNAL_LABELS[c]} for c in text_signals(text)]
