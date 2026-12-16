"""Small adapter so XGBoost can be trained on string labels (LEGITIMATE/PHISHING).

XGBoost requires integer-encoded targets. This wrapper keeps the original string
class labels exposed through ``classes_`` so the rest of the application (which
reuses the exact same code for Random Forest) needs no special casing.
"""
from __future__ import annotations

import numpy as np


class EncodedXGBClassifier:
    def __init__(self, **params):
        from xgboost import XGBClassifier

        self.params = params
        self.model = XGBClassifier(**params)
        self.classes_: np.ndarray | None = None

    def fit(self, X, y):  # noqa: N803
        self.classes_ = np.array(sorted(set(y)))
        mapping = {label: index for index, label in enumerate(self.classes_)}
        encoded = np.array([mapping[value] for value in y])
        self.model.fit(X, encoded)
        return self

    def predict(self, X):  # noqa: N803
        encoded = self.model.predict(X).astype(int)
        return self.classes_[encoded]

    def predict_proba(self, X):  # noqa: N803
        return self.model.predict_proba(X)
