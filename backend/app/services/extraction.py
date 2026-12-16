"""URL extraction from free text (emails and SMS)."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from app.ml.url_features import ensure_scheme, get_hostname, get_registrable_domain

# Full URL (with optional scheme / www) OR bare domain with a plausible TLD.
_URL_PATTERN = re.compile(
    r"(?:(?:https?://|www\.)[^\s<>\"'`]+|"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,24}(?:/[^\s<>\"'`]*)?)",
    re.IGNORECASE,
)

_TRAILING_PUNCT = ".,;:!?)]}»\"'"
MAX_URLS_PER_MESSAGE = 25


def extract_urls(text: str) -> list[dict[str, str]]:
    """Return a de-duplicated, ordered list of ``{original, normalized}`` URLs."""
    if not text:
        return []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for match in _URL_PATTERN.finditer(text):
        raw = match.group(0).strip().rstrip(_TRAILING_PUNCT)
        if not raw or "." not in raw:
            continue
        normalized = ensure_scheme(raw)
        host = get_hostname(normalized)
        if not host or " " in host:
            continue
        # Reject naked file names like "image.png"
        if "." not in host:
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append({"original": raw, "normalized": normalized})
        if len(found) >= MAX_URLS_PER_MESSAGE:
            break
    return found


def domain_of(url: str) -> str:
    return get_registrable_domain(get_hostname(url))


def path_depth_of(url: str) -> int:
    try:
        return len([p for p in urlparse(ensure_scheme(url)).path.split("/") if p])
    except ValueError:
        return 0
