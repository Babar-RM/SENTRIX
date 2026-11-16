"""Shared transaction processing pipeline for SENTRIX.

Provides a unified execution path for both real-time HTTP requests (/predict)
and the streaming replay engine, preventing feature and logic discrepancies.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from app.schemas import ExplainMode, PredictResponse
from app.scoring import FraudScorer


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
        "monitor_data": None,  # Hook for RFC 0005 drift feature values
    }

    return response, record
