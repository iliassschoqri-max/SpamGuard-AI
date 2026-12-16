"""URL data preparation: normalization, de-duplication and stratified split.

The same de-duplication-before-split rule as the NLP pipeline prevents an URL
from appearing in both training and test sets (data leakage).
"""
from __future__ import annotations

import pandas as pd

from ml.common.data import (
    ROOT,
    dataset_version,
    ensure_dir,
    load_params,
    stratified_split,
    write_json,
)

# Imported after ml.common.data so the backend package is on sys.path.
from app.ml.url_features import ensure_scheme, get_hostname  # noqa: E402


def normalize_url(url: str) -> str:
    return ensure_scheme(str(url or "").strip().lower())


def main() -> None:
    params = load_params()["url"]
    raw_path = ROOT / params["raw_file"]
    processed_dir = ensure_dir(ROOT / params["processed_dir"])

    df = pd.read_csv(raw_path, encoding="utf-8")
    if not {"url", "label"}.issubset(df.columns):
        raise SystemExit("Le dataset URL doit contenir les colonnes 'url' et 'label'")

    df["url"] = df["url"].map(normalize_url)
    df["label"] = df["label"].str.upper().str.strip()
    df = df[df["label"].isin(["PHISHING", "LEGITIMATE"])]
    df = df[df["url"].map(lambda u: bool(get_hostname(u)))]
    df = df.drop_duplicates(subset=["url"]).reset_index(drop=True)

    train, val, test = stratified_split(
        df,
        label_col="label",
        val_size=params["val_size"],
        test_size=params["test_size"],
        seed=params["random_state"],
    )

    train.to_csv(processed_dir / "train.csv", index=False, encoding="utf-8")
    val.to_csv(processed_dir / "val.csv", index=False, encoding="utf-8")
    test.to_csv(processed_dir / "test.csv", index=False, encoding="utf-8")

    version = dataset_version(raw_path)
    write_json(
        processed_dir / "dataset_info.json",
        {
            "dataset_version": version,
            "source": params["raw_file"],
            "total_rows": int(len(df)),
            "train_rows": int(len(train)),
            "val_rows": int(len(val)),
            "test_rows": int(len(test)),
            "labels": df["label"].value_counts().to_dict(),
        },
    )
    print(
        f"URL prepare: {len(df)} URLs (dedup) -> train={len(train)} val={len(val)} test={len(test)} "
        f"version={version}"
    )


if __name__ == "__main__":
    main()
