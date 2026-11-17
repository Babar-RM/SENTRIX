"""Population Stability Index (PSI) drift and data quality monitoring for SENTRIX (RFC 0005).

Calculates operational distribution drift on model risk scores and top predictive
features against offline training reference distributions.
"""

from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.config import settings
from app.schemas import (
    DriftFeatureItem,
    DriftFlagRate,
    DriftReferenceMeta,
    DriftResponse,
    DriftTier,
)
from app.storage import PredictionStorage

logger = logging.getLogger("sentrix.drift")


class MonitoringNotConfiguredError(FileNotFoundError):
    """Raised when reference baseline configuration files are missing."""


def calculate_psi(
    actual_proportions: Sequence[float],
    reference_proportions: Sequence[float],
    floor_eps: float = 1e-4,
) -> float:
    """Calculate Population Stability Index (PSI) between actual and reference proportions.

    PSI = sum((a_i - e_i) * ln(a_i / e_i))
    Frequencies are floored at floor_eps (default 1e-4) to prevent division by zero or ln(0).
    """
    if len(actual_proportions) != len(reference_proportions):
        raise ValueError(
            f"Proportion vectors must have identical length: "
            f"actual={len(actual_proportions)}, reference={len(reference_proportions)}"
        )

    psi_total = 0.0
    for a, e in zip(actual_proportions, reference_proportions):
        a_f = max(float(a), floor_eps)
        e_f = max(float(e), floor_eps)
        psi_total += (a_f - e_f) * math.log(a_f / e_f)

    # Clean slight floating point inaccuracies around zero
    return max(0.0, round(psi_total, 4))


def determine_psi_tier(psi_value: float) -> DriftTier:
    """Classify a single PSI value into operational health tiers."""
    if psi_value < 0.10:
        return DriftTier.OK
    elif psi_value <= 0.25:
        return DriftTier.WARNING
    else:
        return DriftTier.ALERT


class DriftCalculator:
    """Evaluates score and feature distribution drift against offline reference statistics."""

    def __init__(
        self,
        storage: Optional[PredictionStorage] = None,
        reference_stats_path: Optional[Path] = None,
        monitored_features_path: Optional[Path] = None,
        cache_ttl_sec: int = 10,
        min_sample_size: int = 300,
    ) -> None:
        self.storage = storage or PredictionStorage()
        self.reference_stats_path = reference_stats_path or settings.REFERENCE_STATS_PATH
        self.monitored_features_path = monitored_features_path or settings.MONITORED_FEATURES_PATH
        self.cache_ttl_sec = cache_ttl_sec
        self.min_sample_size = min_sample_size

        self.reference_stats: Optional[Dict[str, Any]] = None
        self.monitored_features: Optional[List[str]] = None
        self.categorical_features: List[str] = []
        self.numeric_features: List[str] = []

        self._cache: Dict[Tuple[int, Optional[str]], Tuple[float, DriftResponse]] = {}
        self.load_reference_artifacts()

    @property
    def is_configured(self) -> bool:
        """Return True if required reference statistics artifacts are loaded."""
        return self.reference_stats is not None and bool(self.monitored_features)

    def load_reference_artifacts(self) -> None:
        """Load offline baseline distributions from disk."""
        if not self.reference_stats_path.exists() or not self.monitored_features_path.exists():
            logger.warning(
                "Reference baseline artifacts missing: %s or %s",
                self.reference_stats_path,
                self.monitored_features_path,
            )
            self.reference_stats = None
            self.monitored_features = None
            return

        try:
            with open(self.monitored_features_path, "r", encoding="utf-8") as f:
                feat_data = json.load(f)
                self.monitored_features = feat_data.get("features", [])
                self.categorical_features = feat_data.get("categorical_features", [])
                self.numeric_features = feat_data.get("numeric_features", [])

            with open(self.reference_stats_path, "r", encoding="utf-8") as f:
                self.reference_stats = json.load(f)

            logger.info("Drift reference statistics successfully loaded.")
        except Exception as exc:
            logger.error("Failed to parse reference baseline statistics: %s", exc)
            self.reference_stats = None
            self.monitored_features = None

    def calculate_drift(
        self, window: int = 1000, source: Optional[str] = None
    ) -> DriftResponse:
        """Calculate real-time PSI drift across recent predictions."""
        if not self.is_configured:
            raise MonitoringNotConfiguredError(
                "Drift monitoring reference statistics not configured."
            )

        # Check in-memory cache
        cache_key = (window, source)
        now_ts = time.time()
        if cache_key in self._cache:
            cached_time, cached_resp = self._cache[cache_key]
            if (now_ts - cached_time) < self.cache_ttl_sec:
                return cached_resp

        # Fetch recent predictions from storage
        records = self.storage.get_monitor_records(limit=window, source=source)
        n_records = len(records)
        now_iso = datetime.now(timezone.utc).isoformat()

        # Guard: Insufficient data threshold (< 300 records)
        if n_records < self.min_sample_size:
            response = DriftResponse(
                status=DriftTier.INSUFFICIENT_DATA,
                window_size=n_records,
                score_psi=None,
                flag_rate=None,
                features=[],
                reference=DriftReferenceMeta(),
                generated_at=now_iso,
            )
            self._cache[cache_key] = (now_ts, response)
            return response

        # 1. Score PSI & Flag Rate
        scores = [r["score"] for r in records]
        decisions = [r["decision"] for r in records]

        score_cfg = self.reference_stats["score"]
        score_bin_edges = score_cfg["bin_edges"]
        ref_score_props = score_cfg["proportions"]

        score_counts = self._bin_numeric_values(scores, score_bin_edges, count_missing=False)
        actual_score_props = [c / n_records for c in score_counts]
        score_psi = calculate_psi(actual_score_props, ref_score_props)

        # Flag rate (review + block)
        flagged_count = sum(1 for d in decisions if d in ("review", "block"))
        current_flag_rate = round(flagged_count / n_records, 4)
        ref_flag_rate = float(self.reference_stats.get("baseline_flag_rate", 0.0582))

        # 2. Per-feature PSI
        # Parse monitor_json objects for all records
        feature_values_map: Dict[str, List[Any]] = {f: [] for f in self.monitored_features}
        for r in records:
            raw_monitor = r.get("monitor_json")
            data_dict: Dict[str, Any] = {}
            if raw_monitor:
                try:
                    data_dict = json.loads(raw_monitor)
                except Exception:
                    data_dict = {}

            # Also ensure amount is populated from amount column if missing in monitor_json
            if "TransactionAmt" not in data_dict and "amount" in r:
                data_dict["TransactionAmt"] = r["amount"]

            for f in self.monitored_features:
                feature_values_map[f].append(data_dict.get(f))

        feature_items: List[DriftFeatureItem] = []
        num_ref_dict = self.reference_stats.get("numeric_features", {})
        cat_ref_dict = self.reference_stats.get("categorical_features", {})

        for feat in self.monitored_features:
            values = feature_values_map[feat]
            psi_val = 0.0

            if feat in self.numeric_features and feat in num_ref_dict:
                feat_cfg = num_ref_dict[feat]
                bin_edges = feat_cfg["bin_edges"]
                ref_num_props = feat_cfg["proportions"]
                ref_missing = feat_cfg.get("missing_rate", 0.0)

                # 10 numeric bins + 1 missing bucket = 11 buckets
                counts = self._bin_numeric_values(values, bin_edges, count_missing=True)
                act_props = [c / n_records for c in counts]
                full_ref_props = list(ref_num_props) + [ref_missing]
                psi_val = calculate_psi(act_props, full_ref_props)

            elif feat in self.categorical_features and feat in cat_ref_dict:
                feat_cfg = cat_ref_dict[feat]
                top_cats = feat_cfg["categories"]
                ref_prop_dict = feat_cfg["proportions"]

                # Buckets: each top cat, 'other', 'missing'
                counts = self._bin_categorical_values(values, top_cats)
                act_props = [c / n_records for c in counts]

                full_ref_props = [ref_prop_dict.get(cat, 0.0) for cat in top_cats]
                full_ref_props.append(ref_prop_dict.get("other", 1e-4))
                full_ref_props.append(ref_prop_dict.get("missing", 0.0))

                psi_val = calculate_psi(act_props, full_ref_props)

            feature_items.append(
                DriftFeatureItem(
                    name=feat,
                    psi=psi_val,
                    level=determine_psi_tier(psi_val),
                )
            )

        # 3. Composite Health Heuristics (RFC 0005 Section 5.3)
        # alert: Score PSI > 0.25 OR >= 3 features in alert
        # warning: Score PSI > 0.10 OR any single feature in alert OR >= 3 features in warning
        # ok: Otherwise
        score_level = determine_psi_tier(score_psi)
        alert_features_count = sum(1 for item in feature_items if item.level == DriftTier.ALERT)
        warning_features_count = sum(1 for item in feature_items if item.level == DriftTier.WARNING)

        if score_level == DriftTier.ALERT or alert_features_count >= 3:
            composite_status = DriftTier.ALERT
        elif (
            score_level == DriftTier.WARNING
            or alert_features_count >= 1
            or warning_features_count >= 3
        ):
            composite_status = DriftTier.WARNING
        else:
            composite_status = DriftTier.OK

        ref_meta_data = self.reference_stats.get("reference_source", {})
        reference_meta = DriftReferenceMeta(
            features=ref_meta_data.get("features", "train"),
            scores=ref_meta_data.get("scores", "validation"),
        )

        response = DriftResponse(
            status=composite_status,
            window_size=n_records,
            score_psi=score_psi,
            flag_rate=DriftFlagRate(current=current_flag_rate, reference=ref_flag_rate),
            features=feature_items,
            reference=reference_meta,
            generated_at=now_iso,
        )

        self._cache[cache_key] = (now_ts, response)
        return response

    def _bin_numeric_values(
        self, values: List[Any], bin_edges: List[float], count_missing: bool = True
    ) -> List[int]:
        """Bin numeric values into quantile intervals and optional missing bucket."""
        num_intervals = len(bin_edges) - 1
        counts = [0] * num_intervals
        missing_count = 0

        for v in values:
            if v is None:
                missing_count += 1
                continue
            try:
                val = float(v)
                if math.isnan(val):
                    missing_count += 1
                    continue
            except (ValueError, TypeError):
                missing_count += 1
                continue

            # Interval assignment
            if val < bin_edges[0]:
                counts[0] += 1
            elif val >= bin_edges[-1]:
                counts[-1] += 1
            else:
                # Binary search / np.searchsorted
                idx = np.searchsorted(bin_edges, val, side="right") - 1
                idx = max(0, min(idx, num_intervals - 1))
                counts[idx] += 1

        if count_missing:
            counts.append(missing_count)
        return counts

    def _bin_categorical_values(
        self, values: List[Any], top_categories: List[str]
    ) -> List[int]:
        """Bin categorical values into top categories, 'other', and 'missing'."""
        cat_to_idx = {cat: i for i, cat in enumerate(top_categories)}
        counts = [0] * (len(top_categories) + 2)  # top_cats + other + missing
        other_idx = len(top_categories)
        missing_idx = len(top_categories) + 1

        for v in values:
            if v is None:
                counts[missing_idx] += 1
                continue
            s_val = str(v).strip()
            if not s_val or s_val.lower() in ("nan", "none", "null"):
                counts[missing_idx] += 1
            elif s_val in cat_to_idx:
                counts[cat_to_idx[s_val]] += 1
            else:
                counts[other_idx] += 1

        return counts
