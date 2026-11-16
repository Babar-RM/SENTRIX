"""Unit tests for KPI aggregation and analytics calculation against NumPy/Pandas (RFC 0003).
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from app.stats import HIST_BINS, StatsCalculator
from app.storage import PredictionStorage


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Fixture providing a temporary database file initialized with schema."""
    db_file = tmp_path / "stats_test.db"
    storage = PredictionStorage(db_file)
    return db_file


def test_empty_stats_calculation(temp_db: Path):
    """Verify clean zero-state statistics on an empty database."""
    calc = StatsCalculator(temp_db)
    stats = calc.calculate_stats()

    assert stats.total == 0
    assert stats.by_decision["approve"].count == 0
    assert stats.by_decision["approve"].rate == 0.0
    assert stats.amount_by_decision["approve"] == 0.0
    assert stats.latency_ms.p50 == 0.0
    assert stats.latency_ms.p95 == 0.0
    assert stats.latency_ms.p99 == 0.0
    assert stats.score_histogram.counts == [0] * (len(HIST_BINS) - 1)
    assert stats.labeled is None


def test_stats_1000_rows_matches_numpy_and_pandas(temp_db: Path):
    """Verify that StatsCalculator on 1,000 rows exactly matches Pandas and NumPy computations."""
    storage = PredictionStorage(temp_db)
    np.random.seed(42)

    n_samples = 1000
    amounts = np.random.exponential(scale=100.0, size=n_samples) + 1.0
    scores = np.random.beta(a=0.5, b=5.0, size=n_samples)
    latencies = np.random.normal(loc=12.0, scale=4.0, size=n_samples)
    latencies = np.clip(latencies, 1.0, 50.0)

    decisions = []
    for s in scores:
        if s >= 0.4116:
            decisions.append("block")
        elif s >= 0.02:
            decisions.append("review")
        else:
            decisions.append("approve")

    # 200 rows with known ground-truth labels
    actual_labels = [None] * n_samples
    for i in range(200):
        # 15% fraud rate in labeled subset
        actual_labels[i] = 1 if np.random.rand() < 0.15 else 0

    # Insert 1,000 records
    with storage._get_connection() as conn:
        for i in range(n_samples):
            conn.execute(
                """
                INSERT INTO predictions (
                    ts_utc, transaction_id, amount, score, decision,
                    latency_ms, model_version, source, actual_label
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    f"tx_{i}",
                    float(amounts[i]),
                    float(scores[i]),
                    decisions[i],
                    float(latencies[i]),
                    "v1",
                    "simulator",
                    actual_labels[i],
                ),
            )
        conn.commit()

    # Compute via StatsCalculator
    calc = StatsCalculator(temp_db)
    stats = calc.calculate_stats()

    # Reference computation with Pandas & NumPy
    df = pd.DataFrame(
        {
            "amount": amounts,
            "score": scores,
            "decision": decisions,
            "latency": latencies,
            "label": actual_labels,
        }
    )

    # 1. Total count
    assert stats.total == n_samples

    # 2. Counts and rates
    for dec in ["approve", "review", "block"]:
        expected_cnt = int((df["decision"] == dec).sum())
        expected_rate = round(expected_cnt / n_samples, 4)
        assert stats.by_decision[dec].count == expected_cnt
        assert stats.by_decision[dec].rate == expected_rate

        expected_amount = round(float(df[df["decision"] == dec]["amount"].sum()), 2)
        assert stats.amount_by_decision[dec] == expected_amount

    # 3. Latency percentiles match NumPy
    assert stats.latency_ms.p50 == round(float(np.percentile(latencies, 50)), 2)
    assert stats.latency_ms.p95 == round(float(np.percentile(latencies, 95)), 2)
    assert stats.latency_ms.p99 == round(float(np.percentile(latencies, 99)), 2)

    # 4. Score histogram matches NumPy
    clamped = np.clip(scores, 0.0, 1.0)
    expected_hist, _ = np.histogram(clamped, bins=HIST_BINS)
    assert stats.score_histogram.counts == expected_hist.tolist()

    # 5. Labeled evaluation metrics
    labeled_df = df[df["label"].notna()]
    assert stats.labeled is not None
    assert stats.labeled.n == len(labeled_df)

    expected_frauds = int((labeled_df["label"] == 1).sum())
    expected_flagged = int(labeled_df["decision"].isin(["review", "block"]).sum())
    expected_flagged_frauds = int(
        ((labeled_df["label"] == 1) & (labeled_df["decision"].isin(["review", "block"]))).sum()
    )

    assert stats.labeled.frauds == expected_frauds
    assert stats.labeled.flagged == expected_flagged
    assert stats.labeled.flagged_frauds == expected_flagged_frauds

    expected_prec = (
        round(expected_flagged_frauds / expected_flagged, 4) if expected_flagged > 0 else 0.0
    )
    expected_rec = (
        round(expected_flagged_frauds / expected_frauds, 4) if expected_frauds > 0 else 0.0
    )
    assert stats.labeled.precision == expected_prec
    assert stats.labeled.recall == expected_rec


def test_window_minutes_filtering(temp_db: Path):
    """Verify that window_minutes accurately filters out older records."""
    storage = PredictionStorage(temp_db)
    now = datetime.now(timezone.utc)

    # 2 records from 15 minutes ago
    ts_recent = (now - timedelta(minutes=15)).isoformat()
    storage.log_prediction("tx_rec1", 100.0, 0.01, "approve", 5.0, "v1", ts_utc=ts_recent)
    storage.log_prediction("tx_rec2", 200.0, 0.50, "block", 6.0, "v1", ts_utc=ts_recent)

    # 2 records from 3 hours ago
    ts_old = (now - timedelta(hours=3)).isoformat()
    storage.log_prediction("tx_old1", 50.0, 0.01, "approve", 5.0, "v1", ts_utc=ts_old)
    storage.log_prediction("tx_old2", 80.0, 0.01, "approve", 5.0, "v1", ts_utc=ts_old)

    calc = StatsCalculator(temp_db)

    # All-time stats (no window)
    all_time = calc.calculate_stats(window_minutes=None)
    assert all_time.total == 4

    # 60-minute window (should exclude the 3-hour-old transactions)
    windowed = calc.calculate_stats(window_minutes=60)
    assert windowed.total == 2
    assert windowed.window_minutes == 60
    assert windowed.by_decision["block"].count == 1
    assert windowed.by_decision["approve"].count == 1
