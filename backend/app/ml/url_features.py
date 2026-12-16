"""URL feature engineering (string-only, no network).

The exact same functions are used by the training pipelines and by the inference
service, which guarantees train/serve consistency.
"""
from __future__ import annotations

import math
import re
from urllib.parse import parse_qs, urlparse

SUSPICIOUS_KEYWORDS = {
    "login", "signin", "verify", "verification", "secure", "account", "update",
    "confirm", "password", "bank", "banking", "pay", "payment", "wallet", "billing",
    "invoice", "free", "prize", "bonus", "gift", "winner", "urgent", "suspend",
    "unlock", "recover", "auth", "token", "colis", "livraison", "remboursement",
    "compte", "verifier", "paiement", "facture", "gagne", "cadeau",
}

SUSPICIOUS_TLDS = {
    "zip", "mov", "xyz", "top", "click", "country", "tk", "gq", "ml", "cf",
    "work", "rest", "cam", "buzz", "click", "loan", "win", "bid", "stream",
}

_TWO_LEVEL_SECOND = {"co", "com", "gov", "ac", "org", "net", "edu"}

FEATURE_NAMES: list[str] = [
    "url_length",
    "hostname_length",
    "path_length",
    "query_length",
    "num_dots",
    "num_subdomains",
    "num_hyphens",
    "num_digits_host",
    "digit_ratio",
    "num_special_chars",
    "num_params",
    "path_depth",
    "num_encoded_chars",
    "suspicious_keyword_count",
    "has_ip_host",
    "has_https",
    "has_at_symbol",
    "has_punycode",
    "has_port",
    "suspicious_tld",
    "host_entropy",
]


def ensure_scheme(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "http://" + url.lstrip("/")
    return url


def get_hostname(url: str) -> str:
    try:
        parsed = urlparse(ensure_scheme(url))
        return (parsed.hostname or "").lower()
    except ValueError:
        return ""


def get_registrable_domain(hostname: str) -> str:
    """Best-effort registrable domain (enough for look-alike heuristics)."""
    hostname = (hostname or "").lower().strip(".")
    if not hostname:
        return ""
    labels = hostname.split(".")
    if len(labels) < 2:
        return hostname
    if labels[-2] in _TWO_LEVEL_SECOND and len(labels[-1]) == 2 and len(labels) >= 3:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _is_ip_host(hostname: str) -> int:
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", hostname or ""):
        return 1
    if ":" in (hostname or ""):
        return 1
    return 0


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for char in value:
        counts[char] = counts.get(char, 0) + 1
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def extract_url_features(url: str) -> dict[str, float]:
    raw = (url or "").strip()
    normalized = ensure_scheme(raw)
    parsed = urlparse(normalized)
    hostname = (parsed.hostname or "").lower()
    path = parsed.path or ""
    query = parsed.query or ""
    full = normalized

    num_dots = hostname.count(".")
    num_subdomains = max(num_dots - 1, 0) if hostname else 0
    num_hyphens = hostname.count("-")
    num_digits_host = sum(c.isdigit() for c in hostname)
    digit_ratio = (num_digits_host / len(hostname)) if hostname else 0.0
    special_chars = sum(full.count(c) for c in "%?=&@;+_#~")
    params = len(parse_qs(query)) if query else 0
    path_depth = len([p for p in path.split("/") if p])
    encoded = len(re.findall(r"%[0-9A-Fa-f]{2}", full))
    keyword_count = sum(1 for kw in SUSPICIOUS_KEYWORDS if kw in full.lower())
    tld = hostname.rsplit(".", 1)[-1] if "." in hostname else ""

    features = {
        "url_length": float(len(full)),
        "hostname_length": float(len(hostname)),
        "path_length": float(len(path)),
        "query_length": float(len(query)),
        "num_dots": float(num_dots),
        "num_subdomains": float(num_subdomains),
        "num_hyphens": float(num_hyphens),
        "num_digits_host": float(num_digits_host),
        "digit_ratio": float(round(digit_ratio, 4)),
        "num_special_chars": float(special_chars),
        "num_params": float(params),
        "path_depth": float(path_depth),
        "num_encoded_chars": float(encoded),
        "suspicious_keyword_count": float(keyword_count),
        "has_ip_host": float(_is_ip_host(hostname)),
        "has_https": float(parsed.scheme == "https"),
        "has_at_symbol": float("@" in full),
        "has_punycode": float("xn--" in hostname),
        "has_port": float(parsed.port is not None),
        "suspicious_tld": float(tld in SUSPICIOUS_TLDS),
        "host_entropy": float(round(_shannon_entropy(hostname), 4)),
    }
    return features


def features_to_vector(features: dict[str, float]) -> list[float]:
    return [float(features.get(name, 0.0)) for name in FEATURE_NAMES]


def is_private_host(hostname: str) -> bool:
    """SSRF guard: True when the host points to a local / private destination."""
    import ipaddress

    host = (hostname or "").strip().lower().strip("[]")
    if not host:
        return True
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
    except ValueError:
        return False
