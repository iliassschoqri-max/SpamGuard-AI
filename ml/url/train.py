"""Train and compare Random Forest vs XGBoost for URL phishing detection.

Features are extracted from the URL string only (no crawling). The best model on
the validation set is evaluated once on the test set and saved as the champion
URL artifact consumed by ``POST /api/links/analyze``.
"""
from __future__ import annotations

import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from ml.common.data import (
    ROOT,
    binary_metrics,
    ensure_dir,
    load_params,
    model_version,
    prefix_metrics,
    read_json,
    write_json,
)

# Imported after ml.common.data so the backend package is on sys.path.
from app.ml.url_features import FEATURE_NAMES, extract_url_features, features_to_vector  # noqa: E402
from ml.common.tracking import log_run, log_sklearn_model, set_alias  # noqa: E402

MODEL_NAME = "spamguard-url-classifier"

try:
    from app.ml.url_model import EncodedXGBClassifier  # noqa: E402

    HAS_XGBOOST = True
except Exception:  # pragma: no cover - optional dependency
    HAS_XGBOOST = False


def _load_split(path) -> tuple[np.ndarray, list[str]]:
    df = pd.read_csv(path, encoding="utf-8")
    matrix = np.array([features_to_vector(extract_url_features(u)) for u in df["url"]], dtype=float)
    return matrix, df["label"].str.upper().tolist()


def _phishing_proba(estimator, matrix: np.ndarray) -> np.ndarray:
    proba = estimator.predict_proba(matrix)
    classes = list(estimator.classes_)
    index = classes.index("PHISHING") if "PHISHING" in classes else len(classes) - 1
    return proba[:, index]


def _predict_labels(estimator, matrix: np.ndarray, high: float, low: float) -> list[str]:
    proba = _phishing_proba(estimator, matrix)
    labels = []
    for value in proba:
        if value >= high:
            labels.append("PHISHING")
        elif value <= low:
            labels.append("LEGITIMATE")
        else:
            labels.append("A_VERIFIER")
    return labels


def _latency(estimator, urls: list[str]) -> float:
    start = time.perf_counter()
    for url in urls:
        vector = [features_to_vector(extract_url_features(url))]
        estimator.predict_proba(vector)
    elapsed = time.perf_counter() - start
    return round((elapsed / max(len(urls), 1)) * 1000, 3)


def _build_estimator(kind: str, config: dict, seed: int):
    if kind == "random_forest":
        return RandomForestClassifier(
            n_estimators=config["n_estimators"],
            max_depth=config["max_depth"],
            min_samples_leaf=config.get("min_samples_leaf", 1),
            random_state=seed,
            n_jobs=-1,
            class_weight="balanced",
        )
    return EncodedXGBClassifier(
        n_estimators=config["n_estimators"],
        max_depth=config["max_depth"],
        learning_rate=config["learning_rate"],
        random_state=seed,
        n_jobs=-1,
        eval_metric="logloss",
        tree_method="hist",
    )


def main() -> None:
    params = load_params()["url"]
    processed_dir = ROOT / params["processed_dir"]
    artifacts_dir = ensure_dir(ROOT / params["artifacts_dir"])
    info = read_json(processed_dir / "dataset_info.json", {})
    dataset_ver = info.get("dataset_version", "unknown")

    x_train, y_train = _load_split(processed_dir / "train.csv")
    x_val, y_val = _load_split(processed_dir / "val.csv")
    x_test, y_test = _load_split(processed_dir / "test.csv")
    test_urls = pd.read_csv(processed_dir / "test.csv", encoding="utf-8")["url"].tolist()
    val_urls = pd.read_csv(processed_dir / "val.csv", encoding="utf-8")["url"].tolist()

    high = params["high_threshold"]
    low = params["low_threshold"]

    candidates: list[tuple[str, dict]] = [("random_forest", c) for c in params["random_forest"]]
    if HAS_XGBOOST:
        candidates += [("xgboost", c) for c in params["xgboost"]]
    else:
        print("XGBoost non installé — comparaison limitée à Random Forest (voir requirements).")

    results = []
    best = None
    for kind, config in candidates:
        estimator = _build_estimator(kind, config, params["random_state"])
        estimator.fit(x_train, y_train)

        val_labels = _predict_labels(estimator, x_val, high, low)
        # Confusion/metrics on the binary PHISHING vs rest decision for comparability.
        val_pred = ["PHISHING" if p == "PHISHING" else "LEGITIMATE" for p in val_labels]
        val_metrics = binary_metrics(y_val, val_pred, "PHISHING")
        latency = _latency(estimator, val_urls[:300])

        run_name = f"{kind}-{'-'.join(f'{k}{v}' for k, v in config.items())}"
        run_id = log_run(
            experiment="spamguard-url",
            run_name=run_name,
            params={
                "algorithm": kind,
                **config,
                "high_threshold": high,
                "low_threshold": low,
                "dataset_version": dataset_ver,
                "features": FEATURE_NAMES,
            },
            metrics={**prefix_metrics(val_metrics, "val"), "val_latency_ms": latency},
            artifacts={
                "metrics": {"validation": val_metrics},
                "confusion_matrix": {k: val_metrics[k] for k in ("tp", "fp", "tn", "fn")},
            },
        )
        record = {
            "algorithm": kind,
            "config": config,
            "run_id": run_id,
            "val_metrics": val_metrics,
            "latency_ms": latency,
        }
        results.append(record)
        print(
            f"[{kind}{config}] val precision={val_metrics['precision']} recall={val_metrics['recall']} "
            f"f1={val_metrics['f1']} fpr={val_metrics['fpr']} latency={latency}ms"
        )
        score = (val_metrics["f1"], val_metrics["precision"], -val_metrics["fpr"])
        if best is None or score > best[0]:
            best = (score, estimator, record)

    _, champion, champion_record = best

    test_labels = _predict_labels(champion, x_test, high, low)
    test_pred = ["PHISHING" if p == "PHISHING" else "LEGITIMATE" for p in test_labels]
    test_metrics = binary_metrics(y_test, test_pred, "PHISHING")
    test_latency = _latency(champion, test_urls[:300])

    test_run_id = log_run(
        experiment="spamguard-url",
        run_name=f"champion-test-{champion_record['algorithm']}",
        params={"algorithm": champion_record["algorithm"], **champion_record["config"], "dataset_version": dataset_ver},
        metrics={**prefix_metrics(test_metrics, "test"), "test_latency_ms": test_latency},
        artifacts={
            "test_metrics": {"test": test_metrics},
            "confusion_matrix": {k: test_metrics[k] for k in ("tp", "fp", "tn", "fn")},
        },
    )

    version = model_version()
    payload = {"estimator": champion, "feature_names": FEATURE_NAMES}
    joblib.dump(payload, artifacts_dir / "model.joblib")
    metadata = {
        "name": MODEL_NAME,
        "version": version,
        "stage": "champion",
        "run_id": champion_record["run_id"] or test_run_id,
        "dataset_version": dataset_ver,
        "labels": ["LEGITIMATE", "PHISHING"],
        "high_threshold": high,
        "low_threshold": low,
        "algorithm": champion_record["algorithm"],
        "config": champion_record["config"],
        "val_metrics": champion_record["val_metrics"],
        "test_metrics": test_metrics,
        "test_latency_ms": test_latency,
        "trained_at": version,
    }
    write_json(artifacts_dir / "metadata.json", metadata)
    write_json(
        artifacts_dir / "metrics.json",
        {"dataset_version": dataset_ver, "candidates": results, "champion": metadata},
    )

    input_example = pd.DataFrame([features_to_vector(extract_url_features("https://www.google.com"))], columns=FEATURE_NAMES)
    registry = log_sklearn_model(
        champion,
        artifact_path="url_model",
        registered_name=MODEL_NAME,
        input_example=input_example,
    )
    if registry.get("version"):
        set_alias(MODEL_NAME, registry["version"], "champion")
    metadata["registry"] = registry
    write_json(artifacts_dir / "metadata.json", metadata)

    print(
        f"\nChampion URL ({champion_record['algorithm']} {champion_record['config']}) "
        f"test f1={test_metrics['f1']} precision={test_metrics['precision']} "
        f"recall={test_metrics['recall']} fpr={test_metrics['fpr']} latency={test_latency}ms"
    )
    print(f"Artifacts -> {artifacts_dir}")


if __name__ == "__main__":
    main()
