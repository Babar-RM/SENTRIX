"""Core inference and feature alignment engine for SENTRIX.

Responsible for:
- Loading model weights, feature specifications, and decision thresholds.
- Safe type casting, alignment, and mapping unseen categories to NaN.
- Real-time scoring using in-memory LightGBM Booster.
- Strict mapping to operational decision tiers: approve, review, block.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import lightgbm as lgb
import numpy as np
import pandas as pd

from app.config import settings
from app.explain import TreeExplainer
from app.schemas import (
    DecisionTier,
    ExplainMode,
    ModelInfoResponse,
    PredictResponse,
    ReasonItem,
    ThresholdValues,
)

logger = logging.getLogger("sentrix.scoring")


def compute_file_sha256(path: Path) -> str:
    """Calculate the first 8 characters of SHA-256 for artifact provenance."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            sha.update(chunk)
    return sha.hexdigest()


class FraudScorer:
    """High-performance in-memory fraud scorer for the SENTRIX platform."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        feature_spec_path: Optional[Path] = None,
        threshold_path: Optional[Path] = None,
        model_card_path: Optional[Path] = None,
        num_threads: int = 1,
        use_fast_path: bool = True,
        lazy_load: bool = False,
    ) -> None:
        self.model_path = model_path or settings.MODEL_PATH
        self.feature_spec_path = feature_spec_path or settings.FEATURE_SPEC_PATH
        self.threshold_path = threshold_path or settings.THRESHOLD_PATH
        self.model_card_path = model_card_path or settings.MODEL_CARD_PATH
        self.num_threads = num_threads
        self.use_fast_path = use_fast_path

        self.booster: Optional[lgb.Booster] = None
        self.explainer: Optional[TreeExplainer] = None
        self.feature_order: List[str] = []
        self.feature_set: Set[str] = set()
        self.categorical_cols: List[str] = []
        self.categorical_set: Set[str] = set()
        self.categories: Dict[str, List[str]] = {}
        self.category_sets: Dict[str, Set[str]] = {}
        self.cat_to_code: Dict[str, Dict[str, int]] = {}
        self.feature_to_idx: Dict[str, int] = {}
        self.numeric_cols: List[str] = []

        self.review_threshold: float = 0.0200
        self.block_threshold: float = 0.4116
        self.best_iteration: int = 2113
        self.model_version: str = "lgbm-2113-uninitialized"
        self.test_metrics: Optional[Dict[str, Any]] = None

        self._is_loaded = False

        if not lazy_load:
            self.load_artifacts()

    @property
    def is_loaded(self) -> bool:
        """Indicate whether model artifacts are loaded and ready to serve."""
        return self._is_loaded

    def load_artifacts(self) -> None:
        """Load and validate all required model artifacts. Fails fast if any are missing."""
        missing = []
        if not self.threshold_path.exists():
            missing.append(f"Threshold config ({self.threshold_path})")
        if not self.feature_spec_path.exists():
            missing.append(f"Feature spec ({self.feature_spec_path})")
        if not self.model_path.exists():
            missing.append(f"Model booster weights ({self.model_path})")

        if missing:
            err_msg = (
                "SENTRIX Startup Failure: Required artifacts missing:\n"
                + "\n".join(f" - {m}" for m in missing)
                + "\nPlease ensure weights and specifications are in backend/artifacts/."
            )
            logger.error(err_msg)
            raise FileNotFoundError(err_msg)

        # 1. Load thresholds
        with open(self.threshold_path, "r", encoding="utf-8") as f:
            thresh_data = json.load(f)
            self.review_threshold = float(thresh_data.get("review_threshold", 0.02))
            self.block_threshold = float(thresh_data.get("block_threshold", 0.4116))
            self.best_iteration = int(thresh_data.get("best_iteration", 2113))

        # 2. Load feature spec
        with open(self.feature_spec_path, "r", encoding="utf-8") as f:
            spec = json.load(f)
            self.feature_order = spec["feature_order"]
            self.feature_set = set(self.feature_order)
            self.categorical_cols = spec["categorical_cols"]
            self.categorical_set = set(self.categorical_cols)
            self.categories = {c: spec["categories"][c] for c in self.categorical_cols}
            self.category_sets = {c: set(cats) for c, cats in self.categories.items()}
            self.cat_to_code = {
                c: {cat: i for i, cat in enumerate(cats)} for c, cats in self.categories.items()
            }
            self.feature_to_idx = {feat: i for i, feat in enumerate(self.feature_order)}
            self.numeric_cols = [c for c in self.feature_order if c not in self.categorical_set]

        # 3. Load model weights and compute version hash
        sha_prefix = compute_file_sha256(self.model_path)[:8]
        self.model_version = f"lgbm-{self.best_iteration}-{sha_prefix}"
        self.booster = lgb.Booster(model_file=str(self.model_path))
        self.explainer = TreeExplainer(
            self.booster, self.feature_order, num_threads=self.num_threads
        )

        # 4. Load model card if available
        if self.model_card_path.exists():
            try:
                with open(self.model_card_path, "r", encoding="utf-8") as f:
                    self.test_metrics = json.load(f)
            except Exception as e:
                logger.warning("Could not parse model card: %s", e)

        self._is_loaded = True
        logger.info(
            "SENTRIX Scorer initialized successfully: version=%s, features=%d (%d numeric, %d categorical)",
            self.model_version,
            len(self.feature_order),
            len(self.numeric_cols),
            len(self.categorical_cols),
        )

    def build_feature_frame(self, raw_features: Dict[str, Any]) -> Tuple[pd.DataFrame, List[str]]:
        """Construct a single-row aligned DataFrame, gracefully handling missing and unseen values."""
        ignored_fields = [k for k in raw_features if k not in self.feature_set]

        row: Dict[str, Any] = {}

        # Numeric features
        for c in self.numeric_cols:
            val = raw_features.get(c)
            if val is not None:
                try:
                    row[c] = float(val)
                except (ValueError, TypeError):
                    row[c] = np.nan
            else:
                row[c] = np.nan

        # Categorical features
        for c in self.categorical_cols:
            val = raw_features.get(c)
            if val is not None:
                str_val = str(val)
                if str_val in self.category_sets[c]:
                    row[c] = str_val
                else:
                    row[c] = np.nan
            else:
                row[c] = np.nan

        df = pd.DataFrame([row], columns=self.feature_order)

        # Enforce categorical dtype matching training categories
        for c in self.categorical_cols:
            df[c] = pd.Categorical(df[c], categories=self.categories[c])

        return df, ignored_fields

    def build_feature_array(self, raw_features: Dict[str, Any]) -> Tuple[np.ndarray, List[str]]:
        """Construct a contiguous 2D float64 NumPy array directly from raw feature dictionary.

        Bypasses Pandas DataFrame construction for a ~30x feature-alignment speedup (RFC 0008).
        Categorical features are mapped directly to integer category codes.
        """
        n_features = len(self.feature_order)
        arr = np.full((1, n_features), np.nan, dtype=np.float64)
        ignored_fields: List[str] = []

        for k, val in raw_features.items():
            idx = self.feature_to_idx.get(k)
            if idx is None:
                ignored_fields.append(k)
                continue
            if val is None:
                continue

            if k in self.categorical_set:
                str_val = str(val)
                code = self.cat_to_code[k].get(str_val)
                if code is not None:
                    arr[0, idx] = float(code)
            else:
                try:
                    arr[0, idx] = float(val)
                except (ValueError, TypeError):
                    pass

        return arr, ignored_fields

    def determine_decision(self, score: float) -> DecisionTier:
        """Map continuous risk score to operational decision tier."""
        if score >= self.block_threshold:
            return DecisionTier.BLOCK
        elif score >= self.review_threshold:
            return DecisionTier.REVIEW
        else:
            return DecisionTier.APPROVE

    def should_explain(self, decision: DecisionTier, explain_mode: ExplainMode) -> bool:
        """Determine whether TreeSHAP explanations should be evaluated per RFC 0002.

        - explain=false: Never generate explanations.
        - explain=true: Always generate explanations.
        - explain=auto: Generate explanations only for flagged decisions (review or block).
        """
        if explain_mode == ExplainMode.FALSE:
            return False
        if explain_mode == ExplainMode.TRUE:
            return True
        return decision in (DecisionTier.REVIEW, DecisionTier.BLOCK)

    def predict_row(
        self,
        raw_features: Dict[str, Any],
        transaction_id: Optional[str] = None,
        explain_mode: ExplainMode = ExplainMode.AUTO,
        top_k: int = 5,
        use_fast_path: Optional[bool] = None,
    ) -> Tuple[PredictResponse, Any]:
        """Score a single transaction payload, returning prediction response and aligned representation."""
        if not self._is_loaded or self.booster is None:
            raise RuntimeError("FraudScorer is not initialized with model artifacts.")

        tx_id = transaction_id or f"txn_{uuid.uuid4().hex[:12]}"
        fast = self.use_fast_path if use_fast_path is None else use_fast_path

        t_start = time.perf_counter()
        if fast:
            arr, ignored = self.build_feature_array(raw_features)
            feature_input: Any = arr
        else:
            df, ignored = self.build_feature_frame(raw_features)
            feature_input = df

        try:
            raw_scores = self.booster.predict(feature_input, num_threads=self.num_threads)
        except TypeError:
            raw_scores = self.booster.predict(feature_input)

        score = float(raw_scores[0])
        decision = self.determine_decision(score)

        # Conditionally generate explanations
        reasons: Optional[List[ReasonItem]] = None
        if self.should_explain(decision, explain_mode) and self.explainer is not None:
            reasons = self.explainer.explain_frame(feature_input, raw_features, top_k=top_k)

        t_end = time.perf_counter()
        latency_ms = round((t_end - t_start) * 1000, 2)

        resp = PredictResponse(
            transaction_id=tx_id,
            score=round(score, 6),
            decision=decision,
            thresholds=ThresholdValues(
                review=self.review_threshold,
                block=self.block_threshold,
            ),
            model_version=self.model_version,
            latency_ms=latency_ms,
            ignored_fields=ignored,
            reasons=reasons,
        )
        return resp, feature_input

    def score_frame(self, df: pd.DataFrame) -> np.ndarray:
        """Score a pre-constructed, categorical-typed DataFrame (used for parity verification)."""
        if not self._is_loaded or self.booster is None:
            raise RuntimeError("FraudScorer is not initialized with model artifacts.")
        try:
            return self.booster.predict(df, num_threads=self.num_threads)
        except TypeError:
            return self.booster.predict(df)

    def get_model_info(self) -> ModelInfoResponse:
        """Return metadata describing the active model and operational thresholds."""
        return ModelInfoResponse(
            service=settings.PROJECT_NAME,
            model_version=self.model_version,
            feature_count=len(self.feature_order),
            categorical_count=len(self.categorical_cols),
            numeric_count=len(self.numeric_cols),
            thresholds=ThresholdValues(
                review=self.review_threshold,
                block=self.block_threshold,
            ),
            test_metrics=self.test_metrics,
        )
