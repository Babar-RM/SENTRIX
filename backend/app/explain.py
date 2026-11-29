"""Real-time TreeSHAP feature attribution module for SENTRIX.

Computes exact log-odds feature contributions from the LightGBM booster
and formats top-k risk drivers with human-readable descriptions.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

import lightgbm as lgb
import numpy as np
import pandas as pd

from app.schemas import ReasonItem

# Human-readable labels for well-understood IEEE-CIS semantic columns
SEMANTIC_LABELS: Dict[str, str] = {
    "TransactionAmt": "Transaction amount ($)",
    "TransactionDT": "Transaction timestamp offset",
    "ProductCD": "Product category code",
    "P_emaildomain": "Purchaser email domain",
    "R_emaildomain": "Recipient email domain",
    "addr1": "Billing postal/region code",
    "addr2": "Billing country code",
    "dist1": "Distance metric 1 (billing to delivery)",
    "dist2": "Distance metric 2",
    "DeviceType": "Device category (mobile/desktop)",
    "DeviceInfo": "Device hardware/operating environment",
    "id_30": "Operating system version",
    "id_31": "Browser and rendering engine",
}

# Regex pattern rules for anonymized feature groups
PATTERN_RULES: List[tuple[re.Pattern, str]] = [
    (re.compile(r"^card([1-6])$"), "Card attribute {0}"),
    (re.compile(r"^C([0-9]+)$"), "Transaction counting feature {0}"),
    (re.compile(r"^D([0-9]+)$"), "Time-delta feature {0}"),
    (re.compile(r"^M([0-9]+)$"), "Attribute match flag {0}"),
    (re.compile(r"^V([0-9]+)$"), "Vesta engineered feature {0}"),
    (re.compile(r"^id_([0-9]+)$"), "Identity attribute {0}"),
]


def get_feature_label(feature_name: str) -> str:
    """Map a raw dataset column name to a human-readable domain label."""
    if feature_name in SEMANTIC_LABELS:
        return SEMANTIC_LABELS[feature_name]

    for pattern, template in PATTERN_RULES:
        match = pattern.match(feature_name)
        if match:
            return template.format(match.group(1))

    # Clean fallback for any unmapped feature names
    return feature_name.replace("_", " ").capitalize()


def format_feature_value(val: Any) -> Any:
    """Format observed feature value for explanation payload.

    Renders missing or NaN values explicitly as the string 'missing',
    as missingness is a predictive signal in card fraud detection.
    """
    if val is None or pd.isna(val):
        return "missing"

    str_val = str(val).strip()
    if str_val.lower() in ("nan", "none", "null", ""):
        return "missing"

    return str_val


class TreeExplainer:
    """In-memory TreeSHAP explainer utilizing LightGBM's native pred_contrib."""

    def __init__(
        self,
        booster: lgb.Booster,
        feature_order: List[str],
        num_threads: int = 1,
    ) -> None:
        self.booster = booster
        self.feature_order = feature_order
        self.num_features = len(feature_order)
        self.num_threads = num_threads

    def explain_frame(
        self,
        df: Any,
        raw_features: Dict[str, Any],
        top_k: int = 5,
    ) -> List[ReasonItem]:
        """Compute top-k feature attributions for a single-row DataFrame or NumPy array.

        Returns items ordered descending by absolute log-odds contribution.
        """
        # LightGBM booster.predict(df, pred_contrib=True) returns shape (1, num_features + 1)
        try:
            contribs = self.booster.predict(df, pred_contrib=True, num_threads=self.num_threads)
        except TypeError:
            contribs = self.booster.predict(df, pred_contrib=True)

        if isinstance(contribs, list):
            contribs = np.array(contribs)

        # The first n elements are feature contributions; the final element is the baseline
        feature_contribs = contribs[0, : self.num_features]

        # Rank indices by absolute contribution magnitude descending
        abs_contribs = np.abs(feature_contribs)
        top_indices = np.argsort(-abs_contribs)[:top_k]

        reasons: List[ReasonItem] = []
        for idx in top_indices:
            feat_name = self.feature_order[idx]
            contrib = float(feature_contribs[idx])
            direction = "raises_risk" if contrib > 0 else "lowers_risk"

            raw_val = raw_features.get(feat_name)
            display_val = format_feature_value(raw_val)
            label = get_feature_label(feat_name)

            reasons.append(
                ReasonItem(
                    feature=feat_name,
                    label=label,
                    value=display_val,
                    contribution=round(contrib, 4),
                    direction=direction,
                )
            )

        return reasons

    @staticmethod
    def verify_additivity(
        contribs_row: np.ndarray,
        score: float,
        tolerance: float = 1e-6,
    ) -> bool:
        """Verify the mathematical invariant that sigmoid of all contributions equals the score."""
        logit = float(np.sum(contribs_row))
        # Logistic sigmoid function
        prob = 1.0 / (1.0 + np.exp(-logit))
        return abs(prob - score) <= tolerance
