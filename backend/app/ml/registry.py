"""Champion model registry + inference.

The backend loads the champion NLP and URL models from disk at startup and keeps
them in memory. If an artifact is missing (or MLflow is unavailable) the service
keeps working with transparent heuristic fallbacks so it never crashes.
"""
from __future__ import annotations

import json
import logging
import warnings
from pathlib import Path
from threading import Lock
from typing import Any

import joblib

from app.config import settings
from app.ml.text_signals import text_signals
from app.ml.url_features import FEATURE_NAMES, extract_url_features, features_to_vector, get_hostname, get_registrable_domain
from app.ml.url_rules import analyze_url_rules

logger = logging.getLogger("spamguard.registry")


def _load_joblib(path: Path) -> Any:
    """Load a joblib artifact while silencing sklearn version warnings."""
    with warnings.catch_warnings():
        # Scoped suppression only for the artifact load (e.g. sklearn
        # InconsistentVersionWarning when runtime version differs from training).
        warnings.simplefilter("ignore")
        return joblib.load(path)

URL_HIGH_THRESHOLD = 0.70
URL_LOW_THRESHOLD = 0.30

_lock = Lock()
_nlp_cache: "NLPModel | None" = None
_url_cache: "URLModel | None" = None


def artifacts_root() -> Path:
    return Path(settings.ml_artifacts_dir)


# --------------------------------------------------------------------------- #
# NLP
# --------------------------------------------------------------------------- #
class NLPModel:
    def __init__(self, estimator: Any | None, metadata: dict[str, Any]):
        self.estimator = estimator
        self.metadata = metadata
        self.labels = metadata.get("labels", ["HAM", "SPAM"])

    @property
    def name(self) -> str:
        return self.metadata.get("name", "spamguard-nlp-classifier")

    @property
    def version(self) -> str:
        return str(self.metadata.get("version", "0"))

    @property
    def is_fallback(self) -> bool:
        return self.estimator is None

    def _heuristic(self, text: str) -> tuple[str, float]:
        signals = set(text_signals(text))
        weight = {
            "urgency": 0.15, "money": 0.18, "credential_request": 0.22,
            "prize": 0.2, "threat": 0.15, "short_link": 0.12,
            "phone_request": 0.08, "database_marketing": 0.05, "contains_link": 0.03,
        }
        score = sum(weight.get(s, 0.0) for s in signals)
        prob_spam = max(0.02, min(0.98, score + 0.05))
        label = "SPAM" if prob_spam >= 0.5 else "HAM"
        confidence = prob_spam if label == "SPAM" else 1 - prob_spam
        return label, round(float(confidence), 4)

    def predict(self, text: str) -> tuple[str, float]:
        if self.estimator is None:
            return self._heuristic(text)
        try:
            proba = self.estimator.predict_proba([text])[0]
            classes = list(getattr(self.estimator, "classes_", self.labels))
            best = int(proba.argmax())
            label = str(classes[best])
            return label, round(float(proba[best]), 4)
        except Exception:  # pragma: no cover - defensive
            logger.exception("NLP inference failed, using heuristic fallback")
            return self._heuristic(text)


# --------------------------------------------------------------------------- #
# URL
# --------------------------------------------------------------------------- #
class URLModel:
    def __init__(self, payload: dict[str, Any] | None, metadata: dict[str, Any]):
        self.payload = payload
        self.metadata = metadata
        self.labels = metadata.get("labels", ["LEGITIMATE", "PHISHING"])
        self.high_threshold = float(metadata.get("high_threshold", URL_HIGH_THRESHOLD))
        self.low_threshold = float(metadata.get("low_threshold", URL_LOW_THRESHOLD))

    @property
    def name(self) -> str:
        return self.metadata.get("name", "spamguard-url-classifier")

    @property
    def version(self) -> str:
        return str(self.metadata.get("version", "0"))

    @property
    def is_fallback(self) -> bool:
        return self.payload is None

    def _heuristic(self, url: str) -> tuple[str, float, dict[str, float]]:
        rules = analyze_url_rules(url)
        score = min(0.98, 0.15 + rules["score"] * 0.12)
        if rules["blocked"]:
            return "PHISHING", 0.9, {"phishing_proba": 0.9}
        if score >= self.high_threshold:
            return "PHISHING", round(score, 4), {"phishing_proba": score}
        if score <= self.low_threshold:
            return "LEGITIMATE", round(1 - score, 4), {"phishing_proba": score}
        return "A_VERIFIER", round(score, 4), {"phishing_proba": score}

    def predict(self, url: str) -> tuple[str, float, dict[str, float]]:
        if self.payload is None:
            return self._heuristic(url)
        try:
            estimator = self.payload["estimator"]
            feature_names = self.payload.get("feature_names", FEATURE_NAMES)
            features = extract_url_features(url)
            vector = [float(features.get(name, 0.0)) for name in feature_names]
            proba = estimator.predict_proba([vector])[0]
            classes = list(getattr(estimator, "classes_", self.labels))
            class_proba = {str(c): float(p) for c, p in zip(classes, proba)}
            phishing = class_proba.get("PHISHING", 0.0)
            if phishing >= self.high_threshold:
                label = "PHISHING"
            elif phishing <= self.low_threshold:
                label = "LEGITIMATE"
            else:
                label = "A_VERIFIER"
            confidence = phishing if label == "PHISHING" else (1 - phishing if label == "LEGITIMATE" else max(phishing, 1 - phishing))
            return label, round(float(confidence), 4), {"phishing_proba": round(phishing, 4)}
        except Exception:  # pragma: no cover - defensive
            logger.exception("URL inference failed, using heuristic fallback")
            return self._heuristic(url)


# --------------------------------------------------------------------------- #
# Loading / reloading
# --------------------------------------------------------------------------- #
def _load_metadata(directory: Path) -> dict[str, Any]:
    meta_path = directory / "metadata.json"
    if meta_path.exists():
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logger.warning("Invalid metadata.json in %s", directory)
    return {}


def _load_nlp() -> NLPModel:
    directory = artifacts_root() / "nlp"
    metadata = _load_metadata(directory)
    model_path = directory / "model.joblib"
    estimator = None
    if model_path.exists():
        try:
            estimator = _load_joblib(model_path)
        except Exception:  # pragma: no cover - defensive
            logger.exception("Unable to load NLP champion model")
    if estimator is None:
        metadata["stage"] = "fallback"
        logger.warning("NLP champion unavailable, heuristic fallback enabled")
    return NLPModel(estimator, metadata)


def _load_url() -> URLModel:
    directory = artifacts_root() / "url"
    metadata = _load_metadata(directory)
    model_path = directory / "model.joblib"
    payload = None
    if model_path.exists():
        try:
            payload = _load_joblib(model_path)
        except Exception:  # pragma: no cover - defensive
            logger.exception("Unable to load URL champion model")
    if payload is None:
        metadata["stage"] = "fallback"
        logger.warning("URL champion unavailable, heuristic fallback enabled")
    return URLModel(payload, metadata)


def get_nlp_model() -> NLPModel:
    global _nlp_cache
    if _nlp_cache is None:
        with _lock:
            if _nlp_cache is None:
                _nlp_cache = _load_nlp()
    return _nlp_cache


def get_url_model() -> URLModel:
    global _url_cache
    if _url_cache is None:
        with _lock:
            if _url_cache is None:
                _url_cache = _load_url()
    return _url_cache


def reload_models() -> None:
    global _nlp_cache, _url_cache
    with _lock:
        _nlp_cache = None
        _url_cache = None


def model_info() -> dict[str, dict[str, Any]]:
    nlp = get_nlp_model()
    url = get_url_model()

    def info(model: Any) -> dict[str, Any]:
        metrics = (
            model.metadata.get("metrics")
            or model.metadata.get("test_metrics")
            or model.metadata.get("val_metrics")
            or {}
        )
        return {
            "name": model.name,
            "version": model.version,
            "stage": model.metadata.get("stage", "champion"),
            "run_id": model.metadata.get("run_id", ""),
            "dataset_version": model.metadata.get("dataset_version", ""),
            "metrics": metrics,
        }

    return {"nlp": info(nlp), "url": info(url)}
