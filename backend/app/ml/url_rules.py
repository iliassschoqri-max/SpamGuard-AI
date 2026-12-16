"""Complementary security rules for the URL module.

These rules never replace the ML model; they add explainable indicators and a
rule-based risk level that can *raise* the alert level. No link is ever opened,
visited or downloaded, and private/internal destinations are blocked (SSRF).
"""
from __future__ import annotations

from app.ml.url_features import (
    extract_url_features,
    get_hostname,
    get_registrable_domain,
    is_private_host,
)

LOOKALIKE_BRANDS = [
    "google", "gmail", "facebook", "instagram", "whatsapp", "apple", "microsoft",
    "outlook", "paypal", "amazon", "netflix", "twitter", "linkedin", "dropbox",
    "dhl", "fedex", "orange", "inwi", "maroctelecom", "attijariwafa", "bmce",
    "cih", "banque", "societegenerale", "payzone", "cmi",
]

# Human-readable labels exposed to the UI.
INDICATOR_LABELS = {
    "private_or_internal_host": "Destination interne / privée (bloquée)",
    "ip_host": "Adresse IP utilisée comme domaine",
    "lookalike_domain": "Domaine ressemblant à une marque connue",
    "punycode": "Domaine encodé (punycode / homographe)",
    "at_symbol": "Présence de '@' trompeur dans l'URL",
    "many_subdomains": "Nombre de sous-domaines inhabituel",
    "suspicious_keyword": "Mot-clé suspect (login, verify, paiement...)",
    "suspicious_tld": "Extension de domaine à risque",
    "very_long_url": "URL anormalement longue",
    "encoded_chars": "Caractères encodés (%xx)",
    "no_https": "Connexion non chiffrée (HTTP)",
    "hyphen_in_domain": "Tirets multiples dans le domaine",
    "digits_in_host": "Nombreuses chiffres dans le domaine",
    "high_entropy_host": "Domaine aléatoire (entropie élevée)",
    "unusual_port": "Port non standard",
}


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            substitute = previous[j - 1] + (ca != cb)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def _lookalike_domain(hostname: str) -> bool:
    registrable = get_registrable_domain(hostname)
    sld = registrable.split(".")[0] if registrable else ""
    for brand in LOOKALIKE_BRANDS:
        if brand in registrable:
            # Brand present but not as the exact registrable label -> suspicious
            if sld != brand:
                return True
            continue
        if _levenshtein(brand, sld) <= 1 and len(sld) >= 4:
            return True
    return False


def analyze_url_rules(url: str) -> dict:
    """Return rule indicators, a rule-based risk level and an SSRF block flag."""
    features = extract_url_features(url)
    hostname = get_hostname(url)
    registrable = get_registrable_domain(hostname)

    indicators: list[str] = []
    score = 0
    blocked = False

    if is_private_host(hostname):
        indicators.append("private_or_internal_host")
        blocked = True
        score += 5

    if features["has_ip_host"]:
        indicators.append("ip_host")
        score += 3
    if _lookalike_domain(hostname):
        indicators.append("lookalike_domain")
        score += 2
    if features["has_punycode"]:
        indicators.append("punycode")
        score += 3
    if features["has_at_symbol"]:
        indicators.append("at_symbol")
        score += 3
    if features["num_subdomains"] >= 3:
        indicators.append("many_subdomains")
        score += 1
    if features["suspicious_keyword_count"] >= 1:
        indicators.append("suspicious_keyword")
        score += 1
    if features["suspicious_tld"]:
        indicators.append("suspicious_tld")
        score += 2
    if features["url_length"] > 110:
        indicators.append("very_long_url")
        score += 1
    if features["num_encoded_chars"] >= 1:
        indicators.append("encoded_chars")
        score += 1
    if not features["has_https"]:
        indicators.append("no_https")
    if features["num_hyphens"] >= 2:
        indicators.append("hyphen_in_domain")
        score += 1
    if features["num_digits_host"] >= 4:
        indicators.append("digits_in_host")
        score += 1
    if features["host_entropy"] > 4.0:
        indicators.append("high_entropy_host")
        score += 1
    if features["has_port"]:
        indicators.append("unusual_port")
        score += 1

    if blocked or score >= 5:
        rule_risk = "HIGH"
    elif score >= 2:
        rule_risk = "MEDIUM"
    else:
        rule_risk = "LOW"

    return {
        "url": url,
        "hostname": hostname,
        "registrable_domain": registrable,
        "indicators": indicators,
        "indicator_labels": [INDICATOR_LABELS.get(code, code) for code in indicators],
        "score": score,
        "rule_risk": rule_risk,
        "blocked": blocked,
        "features": features,
    }


def combine_risk(model_label: str, model_confidence: float, rule_risk: str, blocked: bool) -> str:
    """Combine the ML verdict and the complementary rules into a final level."""
    if blocked:
        return "HIGH"
    order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    base = "LOW"
    if model_label == "PHISHING":
        base = "HIGH" if model_confidence >= 0.75 else "MEDIUM"
    elif model_label == "A_VERIFIER":
        base = "MEDIUM"
    return max([base, rule_risk], key=lambda level: order[level])
