"""Optional MLflow tracking helpers.

Tracking never blocks training: if MLflow is unavailable or misconfigured the
pipeline logs a warning and keeps producing the champion artifacts on disk.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from ml.common.data import ROOT

logger = logging.getLogger("spamguard.mlflow")

# SQLite backend is required by modern MLflow (file store is deprecated) and
# enables the model registry + aliases. Override with MLFLOW_TRACKING_URI.
TRACKING_URI = os.environ.get(
    "MLFLOW_TRACKING_URI", f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}"
)


def _mlflow():
    try:
        import mlflow

        mlflow.set_tracking_uri(TRACKING_URI)
        return mlflow
    except Exception:  # pragma: no cover - optional dependency
        return None


def _flatten(prefix: str, value: Any, out: dict[str, Any]) -> None:
    if isinstance(value, dict):
        for key, sub in value.items():
            _flatten(f"{prefix}.{key}" if prefix else str(key), sub, out)
    elif isinstance(value, (list, tuple)):
        out[prefix] = json.dumps(value)
    else:
        out[prefix] = value


def log_run(
    experiment: str,
    run_name: str,
    params: dict[str, Any],
    metrics: dict[str, Any],
    artifacts: dict[str, Any] | None = None,
) -> str:
    mlflow = _mlflow()
    if mlflow is None:
        logger.warning("MLflow indisponible — run '%s' non enregistré", run_name)
        return ""

    flat_params: dict[str, Any] = {}
    _flatten("", params, flat_params)
    safe_params = {
        key: value if isinstance(value, (int, float, bool, str)) else str(value)
        for key, value in flat_params.items()
    }
    numeric_metrics = {
        key: float(value) for key, value in metrics.items() if isinstance(value, (int, float))
    }

    try:
        mlflow.set_experiment(experiment)
        with mlflow.start_run(run_name=run_name) as run:
            mlflow.log_params(safe_params)
            mlflow.log_metrics(numeric_metrics)
            if artifacts:
                with tempfile.TemporaryDirectory() as tmp:
                    for name, payload in artifacts.items():
                        path = Path(tmp) / f"{name}.json"
                        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
                        mlflow.log_artifact(str(path))
            return run.info.run_id
    except Exception:  # pragma: no cover - defensive
        logger.exception("Échec de l'enregistrement MLflow du run %s", run_name)
        return ""


def log_sklearn_model(
    estimator: Any,
    artifact_path: str,
    registered_name: str,
    input_example: Any = None,
) -> dict:
    """Log a model and try to register it. Returns {uri, version} safely."""
    mlflow = _mlflow()
    if mlflow is None:
        return {}
    try:
        import mlflow.sklearn

        with mlflow.start_run(run_name=f"{registered_name}-model"):
            info = mlflow.sklearn.log_model(
                estimator,
                artifact_path=artifact_path,
                registered_model_name=registered_name,
                input_example=input_example,
                # cloudpickle avoids skops' strict trust checks on tree ensembles.
                serialization_format="cloudpickle",
            )
        return {"uri": getattr(info, "model_uri", ""), "version": ""}
    except Exception:  # pragma: no cover - defensive
        logger.exception("Enregistrement du modèle %s dans MLflow échoué", registered_name)
        return {}


def set_alias(registered_name: str, version: str, alias: str) -> bool:
    try:
        from mlflow import MlflowClient

        client = MlflowClient(tracking_uri=TRACKING_URI)
        client.set_registered_model_alias(registered_name, alias, str(version))
        return True
    except Exception:  # pragma: no cover - optional registry
        logger.warning("Impossible de définir l'alias %s pour %s", alias, registered_name)
        return False
