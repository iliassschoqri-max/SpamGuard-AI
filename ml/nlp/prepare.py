"""NLP data preparation: cleaning, de-duplication and stratified split.

De-duplication happens *before* the split to avoid data leakage between the
training, validation and test sets.
"""
from __future__ import annotations

import re

import pandas as pd

from ml.common.data import (
    ROOT,
    dataset_version,
    ensure_dir,
    load_params,
    stratified_split,
    write_json,
)

WHITESPACE = re.compile(r"\s+")


def clean_text(value: str) -> str:
    text = str(value or "").replace("\u200b", " ").strip()
    return WHITESPACE.sub(" ", text)


def main() -> None:
    params = load_params()["nlp"]
    raw_path = ROOT / params["raw_file"]
    processed_dir = ensure_dir(ROOT / params["processed_dir"])

    df = pd.read_csv(raw_path, encoding="utf-8")
    required = {"channel", "label", "content"}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f"Colonnes manquantes dans le dataset NLP: {missing}")

    df["content"] = df["content"].map(clean_text)
    df["subject"] = df.get("subject", "").fillna("").map(clean_text) if "subject" in df.columns else ""
    df["text"] = (df["subject"].astype(str) + " " + df["content"].astype(str)).str.strip()
    df["label"] = df["label"].str.upper().str.strip()
    df["channel"] = df["channel"].str.upper().str.strip()
    df = df[df["text"].str.len() > 0]
    df = df.drop_duplicates(subset=["text"]).reset_index(drop=True)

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
            "channels": df["channel"].value_counts().to_dict(),
            "labels": df["label"].value_counts().to_dict(),
        },
    )
    print(
        f"NLP prepare: {len(df)} rows (dedup) -> train={len(train)} val={len(val)} test={len(test)} "
        f"version={version}"
    )


if __name__ == "__main__":
    main()
