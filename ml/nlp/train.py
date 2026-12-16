"""Train and compare Multinomial Naive Bayes vs Logistic Regression (TF-IDF).

Two configurations per algorithm are compared on the validation set (>= 4 MLflow
runs). The best candidate is evaluated once on the held-out test set, saved as the
champion artifact and (optionally) registered in MLflow.
"""
from __future__ import annotations

import time

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

from ml.common.data import (
    ARTIFACTS_DIR,
    ROOT,
    binary_metrics,
    ensure_dir,
    load_params,
    model_version,
    prefix_metrics,
    read_json,
    write_json,
)
from ml.common.tracking import log_run, log_sklearn_model, set_alias

MODEL_NAME = "spamguard-nlp-classifier"


def _load_split(path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    if "text" not in df.columns:
        subject = df["subject"].astype(str) if "subject" in df.columns else ""
        df["text"] = (subject + " " + df["content"].astype(str)).str.strip()
    df["label"] = df["label"].str.upper()
    if "channel" not in df.columns:
        df["channel"] = "SMS"
    df["channel"] = df["channel"].str.upper()
    return df


def _build_pipeline(kind: str, params: dict, nlp_params: dict) -> Pipeline:
    vectorizer = TfidfVectorizer(
        ngram_range=(1, nlp_params["ngram_max"]),
        max_features=nlp_params["max_features"],
        min_df=nlp_params["min_df"],
        sublinear_tf=True,
        strip_accents="unicode",
    )
    if kind == "naive_bayes":
        classifier = MultinomialNB(alpha=params["alpha"])
    else:
        classifier = LogisticRegression(C=params["C"], max_iter=params["max_iter"])
    return Pipeline([("tfidf", vectorizer), ("clf", classifier)])


def _evaluate_per_channel(model, df: pd.DataFrame) -> dict:
    metrics: dict = {}
    for channel in sorted(df["channel"].unique()):
        subset = df[df["channel"] == channel]
        if subset.empty:
            continue
        preds = model.predict(subset["text"].tolist())
        channel_metrics = binary_metrics(subset["label"].tolist(), list(preds), "SPAM")
        metrics.update(prefix_metrics(channel_metrics, channel.lower()))
    return metrics


def _latency(model, texts: list[str]) -> float:
    start = time.perf_counter()
    for text in texts:
        model.predict([text])
    elapsed = time.perf_counter() - start
    return round((elapsed / max(len(texts), 1)) * 1000, 3)


def main() -> None:
    params = load_params()["nlp"]
    processed_dir = ROOT / params["processed_dir"]
    artifacts_dir = ensure_dir(ROOT / params["artifacts_dir"])
    info = read_json(processed_dir / "dataset_info.json", {})
    dataset_ver = info.get("dataset_version", "unknown")

    train = _load_split(processed_dir / "train.csv")
    val = _load_split(processed_dir / "val.csv")
    test = _load_split(processed_dir / "test.csv")

    candidates = []
    for alpha in params["naive_bayes_alphas"]:
        candidates.append(("naive_bayes", {"alpha": alpha}))
    for config in params["logistic_regression"]:
        candidates.append(("logistic_regression", config))

    results = []
    best = None
    for kind, config in candidates:
        model = _build_pipeline(kind, config, params)
        model.fit(train["text"].tolist(), train["label"].tolist())

        val_preds = model.predict(val["text"].tolist())
        val_metrics = binary_metrics(val["label"].tolist(), list(val_preds), "SPAM")
        per_channel = _evaluate_per_channel(model, val)
        latency = _latency(model, val["text"].tolist()[:200])

        run_name = f"{kind}-{'-'.join(f'{k}{v}' for k, v in config.items())}"
        flat_metrics = {
            **prefix_metrics(val_metrics, "val"),
            **per_channel,
            "val_latency_ms": latency,
        }
        run_id = log_run(
            experiment="spamguard-nlp",
            run_name=run_name,
            params={
                "algorithm": kind,
                **config,
                "ngram_max": params["ngram_max"],
                "max_features": params["max_features"],
                "min_df": params["min_df"],
                "dataset_version": dataset_ver,
            },
            metrics=flat_metrics,
            artifacts={
                "metrics": {"validation": val_metrics, "per_channel": per_channel},
                "confusion_matrix": {
                    k: val_metrics[k] for k in ("tp", "fp", "tn", "fn")
                },
            },
        )
        record = {
            "algorithm": kind,
            "config": config,
            "run_id": run_id,
            "val_metrics": val_metrics,
            "per_channel": per_channel,
            "latency_ms": latency,
        }
        results.append(record)
        print(
            f"[{kind}{config}] val precision={val_metrics['precision']} recall={val_metrics['recall']} "
            f"f1={val_metrics['f1']} fpr={val_metrics['fpr']} latency={latency}ms"
        )
        score = (val_metrics["f1"], val_metrics["precision"], -val_metrics["fpr"])
        if best is None or score > best[0]:
            best = (score, model, record)

    _, champion, champion_record = best
    test_preds = champion.predict(test["text"].tolist())
    test_metrics = binary_metrics(test["label"].tolist(), list(test_preds), "SPAM")
    test_per_channel = _evaluate_per_channel(champion, test)

    # Log the champion and its single test evaluation (numbers only, no content).
    test_run_id = log_run(
        experiment="spamguard-nlp",
        run_name=f"champion-test-{champion_record['algorithm']}",
        params={
            "algorithm": champion_record["algorithm"],
            **champion_record["config"],
            "dataset_version": dataset_ver,
        },
        metrics={
            **prefix_metrics(test_metrics, "test"),
            **prefix_metrics(test_per_channel, "test_channel"),
            "test_latency_ms": _latency(champion, test["text"].tolist()[:200]),
        },
        artifacts={
            "test_metrics": {"test": test_metrics, "per_channel": test_per_channel},
            "confusion_matrix": {k: test_metrics[k] for k in ("tp", "fp", "tn", "fn")},
        },
    )

    version = model_version()
    joblib.dump(champion, artifacts_dir / "model.joblib")
    metadata = {
        "name": MODEL_NAME,
        "version": version,
        "stage": "champion",
        "run_id": champion_record["run_id"] or test_run_id,
        "dataset_version": dataset_ver,
        "labels": ["HAM", "SPAM"],
        "algorithm": champion_record["algorithm"],
        "config": champion_record["config"],
        "val_metrics": champion_record["val_metrics"],
        "test_metrics": test_metrics,
        "test_per_channel": test_per_channel,
        "trained_at": version,
    }
    write_json(artifacts_dir / "metadata.json", metadata)
    write_json(
        artifacts_dir / "metrics.json",
        {"dataset_version": dataset_ver, "candidates": results, "champion": metadata},
    )

    registry = log_sklearn_model(
        champion,
        artifact_path="nlp_model",
        registered_name=MODEL_NAME,
        input_example=["Votre colis est bloqué, cliquez ici"],
    )
    if registry.get("version"):
        set_alias(MODEL_NAME, registry["version"], "champion")
    metadata["registry"] = registry
    write_json(artifacts_dir / "metadata.json", metadata)

    print(
        f"\nChampion NLP ({champion_record['algorithm']} {champion_record['config']}) "
        f"test f1={test_metrics['f1']} precision={test_metrics['precision']} "
        f"recall={test_metrics['recall']} fpr={test_metrics['fpr']}"
    )
    print(f"Artifacts -> {artifacts_dir}")


if __name__ == "__main__":
    main()
