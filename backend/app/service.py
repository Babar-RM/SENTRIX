"""Shared transaction processing pipeline for SENTRIX.

Provides a unified execution path for both real-time HTTP requests (/predict)
and the streaming replay engine, preventing feature and logic discrepancies.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.schemas import ExplainMode, PredictResponse
from app.scoring import FraudScorer

_MONITORED_FEATURES: Optional[List[str]] = None


def get_monitored_features() -> List[str]:
    """Retrieve list of feature names tracked for drift detection (RFC 0005)."""
    global _MONITORED_FEATURES
    if _MONITORED_FEATURES is None:
        if settings.MONITORED_FEATURES_PATH.exists():
            try:
                with open(settings.MONITORED_FEATURES_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    _MONITORED_FEATURES = data.get("features", [])
            except Exception:
                _MONITORED_FEATURES = []
        else:
            _MONITORED_FEATURES = []
    return _MONITORED_FEATURES


def process_transaction(
    scorer: FraudScorer,
    raw_features: Dict[str, Any],
    transaction_id: Optional[str] = None,
    source: str = "api",
    actual_label: Optional[int] = None,
    explain_mode: ExplainMode = ExplainMode.AUTO,
    top_k: int = 5,
) -> Tuple[PredictResponse, Dict[str, Any]]:
    """Process a single transaction payload through alignment, scoring, and explanation.

    Returns the PredictResponse schema and a dictionary formatted for database logging.
    """
    response, df = scorer.predict_row(
        raw_features=raw_features,
        transaction_id=transaction_id,
        explain_mode=explain_mode,
        top_k=top_k,
    )

    raw_dt = raw_features.get("TransactionDT")
    tx_dt: Optional[int] = None
    if raw_dt is not None:
        try:
            tx_dt = int(raw_dt)
        except (ValueError, TypeError):
            tx_dt = None

    try:
        amt = float(raw_features.get("TransactionAmt", 0.0))
    except (ValueError, TypeError):
        amt = 0.0

    # Extract monitored feature values for drift monitoring (RFC 0005)
    monitored_cols = get_monitored_features()
    monitor_data: Optional[Dict[str, Any]] = None
    if monitored_cols:
        monitor_data = {}
        for col in monitored_cols:
            if col in raw_features:
                monitor_data[col] = raw_features[col]
        # Always ensure TransactionAmt is stored
        if "TransactionAmt" not in monitor_data:
            monitor_data["TransactionAmt"] = amt

    record: Dict[str, Any] = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "transaction_id": response.transaction_id,
        "transaction_dt": tx_dt,
        "amount": amt,
        "score": response.score,
        "decision": response.decision.value,
        "latency_ms": response.latency_ms,
        "model_version": response.model_version,
        "source": source,
        "actual_label": actual_label,
        "reasons": response.reasons,
        "monitor_data": monitor_data,
    }

    return response, record
