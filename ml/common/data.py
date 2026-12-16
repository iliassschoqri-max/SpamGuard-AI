"""Shared data utilities: paths, hashing, splitting and metrics."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
ML_DIR = ROOT / "ml"
DATA_DIR = ML_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = BACKEND / "app" / "ml" / "artifacts"
PARAMS_PATH = ROOT / "params.yaml"

# Make the backend importable (to reuse the *exact same* feature functions).
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def load_params() -> dict:
    with PARAMS_PATH.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_version(path: Path) -> str:
    """Short, reproducible dataset version derived from the file content hash."""
    if not path.exists():
        return "unknown"
    return sha256_file(path)[:12]


def write_json(path: Path, payload: dict) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path, default: dict | None = None) -> dict:
    if not path.exists():
        return default or {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default or {}


def model_version() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")


def stratified_split(
    df: pd.DataFrame, label_col: str, val_size: float, test_size: float, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from sklearn.model_selection import train_test_split

    train_val, test = train_test_split(
        df, test_size=test_size, random_state=seed, stratify=df[label_col]
    )
    relative_val = val_size / (1.0 - test_size)
    train, val = train_test_split(
        train_val, test_size=relative_val, random_state=seed, stratify=train_val[label_col]
    )
    return train.reset_index(drop=True), val.reset_index(drop=True), test.reset_index(drop=True)


def binary_metrics(y_true, y_pred, positive_label: str) -> dict:
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
    )

    labels = sorted(set(list(y_true) + list(y_pred)))
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    # Locate the positive class index.
    pos = labels.index(positive_label) if positive_label in labels else 0
    tn = int(sum(cm[i][j] for i in range(len(labels)) for j in range(len(labels)) if i != pos and j != pos))
    fp = int(sum(cm[i][pos] for i in range(len(labels)) if i != pos))
    fn = int(sum(cm[pos][j] for j in range(len(labels)) if j != pos))
    tp = int(cm[pos][pos])
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, pos_label=positive_label, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, pos_label=positive_label, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, pos_label=positive_label, zero_division=0)), 4),
        "fpr": round(float(fpr), 4),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def prefix_metrics(metrics: dict, prefix: str) -> dict:
    return {f"{prefix}_{key}": value for key, value in metrics.items()}
