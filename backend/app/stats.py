"""Analytical KPI and aggregation computation module for SENTRIX."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional

import numpy as np

from app.schemas import (
    DecisionStatsItem,
    LabeledStats,
    LatencyPercentiles,
    ScoreHistogram,
    StatsResponse,
)

HIST_BINS: List[float] = [0.0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7, 1.0]


class StatsCalculator:
    """Computes real-time KPIs, latency percentiles, and score distributions from storage."""

    def __init__(self, db_path: str) -> None:
        self.db_path = str(db_path)

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def calculate_stats(self, window_minutes: Optional[int] = None) -> StatsResponse:
        """Compute live statistics over a rolling window or all recorded history."""
        query = "SELECT amount, score, decision, latency_ms, actual_label FROM predictions"
        params: List[Any] = []

        if window_minutes is not None and window_minutes > 0:
            cutoff = (datetime.now(timezone.utc) - timedelta(minutes=window_minutes)).isoformat()
            query += " WHERE ts_utc >= ?"
            params.append(cutoff)

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        total = len(rows)

        # Baseline empty state
        if total == 0:
            return StatsResponse(
                total=0,
                window_minutes=window_minutes,
                by_decision={
                    "approve": DecisionStatsItem(count=0, rate=0.0),
                    "review": DecisionStatsItem(count=0, rate=0.0),
                    "block": DecisionStatsItem(count=0, rate=0.0),
                },
                amount_by_decision={"approve": 0.0, "review": 0.0, "block": 0.0},
                latency_ms=LatencyPercentiles(p50=0.0, p95=0.0, p99=0.0),
                score_histogram=ScoreHistogram(bins=HIST_BINS, counts=[0] * (len(HIST_BINS) - 1)),
                labeled=None,
            )

        amounts = [float(r["amount"]) for r in rows]
        scores = np.array([float(r["score"]) for r in rows], dtype=np.float64)
        latencies = np.array([float(r["latency_ms"]) for r in rows], dtype=np.float64)
        decisions = [r["decision"].lower() for r in rows]
        actual_labels = [r["actual_label"] for r in rows]

        # 1. Tier breakdowns
        counts_by_decision = {"approve": 0, "review": 0, "block": 0}
        amount_by_decision = {"approve": 0.0, "review": 0.0, "block": 0.0}

        for dec, amt in zip(decisions, amounts, strict=False):
            if dec in counts_by_decision:
                counts_by_decision[dec] += 1
                amount_by_decision[dec] += amt

        by_decision = {
            dec: DecisionStatsItem(
                count=cnt,
                rate=round(cnt / total, 4),
            )
            for dec, cnt in counts_by_decision.items()
        }

        # 2. Latency percentiles
        p50 = float(np.percentile(latencies, 50))
        p95 = float(np.percentile(latencies, 95))
        p99 = float(np.percentile(latencies, 99))
        latency_stats = LatencyPercentiles(
            p50=round(p50, 2),
            p95=round(p95, 2),
            p99=round(p99, 2),
        )

        # 3. Score distribution histogram
        # Clamps score between 0 and 1
        clamped_scores = np.clip(scores, 0.0, 1.0)
        hist_counts, _ = np.histogram(clamped_scores, bins=HIST_BINS)
        score_histogram = ScoreHistogram(bins=HIST_BINS, counts=hist_counts.tolist())

        # 4. Labeled transactions performance (if any rows have ground truth)
        labeled_stats: Optional[LabeledStats] = None
        labeled_indices = [i for i, lbl in enumerate(actual_labels) if lbl is not None]

        if labeled_indices:
            n_labeled = len(labeled_indices)
            lbl_frauds = sum(1 for i in labeled_indices if actual_labels[i] == 1)
            lbl_flagged = sum(1 for i in labeled_indices if decisions[i] in ("review", "block"))
            lbl_flagged_frauds = sum(
                1
                for i in labeled_indices
                if actual_labels[i] == 1 and decisions[i] in ("review", "block")
            )

            precision = round(lbl_flagged_frauds / lbl_flagged, 4) if lbl_flagged > 0 else 0.0
            recall = (
                round(lbl_frauds / lbl_frauds, 4)
                if lbl_frauds > 0 and lbl_flagged_frauds == lbl_frauds
                else (round(lbl_flagged_frauds / lbl_frauds, 4) if lbl_frauds > 0 else 0.0)
            )

            labeled_stats = LabeledStats(
                n=n_labeled,
                frauds=lbl_frauds,
                flagged=lbl_flagged,
                flagged_frauds=lbl_flagged_frauds,
                precision=precision,
                recall=recall,
            )

        return StatsResponse(
            total=total,
            window_minutes=window_minutes,
            by_decision=by_decision,
            amount_by_decision={k: round(v, 2) for k, v in amount_by_decision.items()},
            latency_ms=latency_stats,
            score_histogram=score_histogram,
            labeled=labeled_stats,
        )
