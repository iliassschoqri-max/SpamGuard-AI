"""Run the full reproducible pipeline: generate -> prepare -> train (NLP + URL)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = [
    ["python", "-m", "ml.data.generate_datasets"],
    ["python", "-m", "ml.nlp.prepare"],
    ["python", "-m", "ml.url.prepare"],
    ["python", "-m", "ml.nlp.train"],
    ["python", "-m", "ml.url.train"],
]


def main() -> int:
    for step in STEPS:
        print(f"\n=== {' '.join(step)} ===")
        result = subprocess.run(step, cwd=ROOT)
        if result.returncode != 0:
            print(f"Étape échouée: {' '.join(step)}")
            return result.returncode
    print("\nPipeline terminé. Les modèles champions sont dans backend/app/ml/artifacts/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
