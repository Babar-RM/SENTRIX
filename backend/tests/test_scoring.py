"""Unit tests for SENTRIX FraudScorer logic and feature alignment.
"""

from pathlib import Path
from unittest.mock import MagicMock
import numpy as np
import pandas as pd
import pytest

from app.schemas import DecisionTier
from app.scoring import FraudScorer


@pytest.fixture
def dummy_scorer(tmp_path: Path) -> FraudScorer:
    """Create a configured FraudScorer instance with synthetic specifications for unit testing."""
    scorer = FraudScorer(lazy_load=True)
    scorer.feature_order = ["TransactionAmt", "ProductCD", "card1", "addr1"]
    scorer.feature_set = set(scorer.feature_order)
    scorer.categorical_cols = ["ProductCD"]
    scorer.categorical_set = {"ProductCD"}
    scorer.categories = {"ProductCD": ["W", "C", "R", "H"]}
    scorer.category_sets = {"ProductCD": {"W", "C", "R", "H"}}
    scorer.numeric_cols = ["TransactionAmt", "card1", "addr1"]
    scorer.review_threshold = 0.0200
    scorer.block_threshold = 0.4116
    scorer.best_iteration = 2113
    scorer.model_version = "lgbm-2113-test1234"
    scorer._is_loaded = True
    return scorer


def test_determine_decision_boundaries(dummy_scorer: FraudScorer):
    """Verify exact threshold boundary mappings per RFC 0001."""
    # Low risk -> approve
    assert dummy_scorer.determine_decision(0.0) == DecisionTier.APPROVE
    assert dummy_scorer.determine_decision(0.019999) == DecisionTier.APPROVE

    # Review threshold boundary (0.02)
    assert dummy_scorer.determine_decision(0.020000) == DecisionTier.REVIEW
    assert dummy_scorer.determine_decision(0.150000) == DecisionTier.REVIEW
    assert dummy_scorer.determine_decision(0.411599) == DecisionTier.REVIEW

    # Block threshold boundary (0.4116)
    assert dummy_scorer.determine_decision(0.411600) == DecisionTier.BLOCK
    assert dummy_scorer.determine_decision(0.950000) == DecisionTier.BLOCK
    assert dummy_scorer.determine_decision(1.000000) == DecisionTier.BLOCK


def test_build_feature_frame_handling(dummy_scorer: FraudScorer):
    """Verify feature alignment, categorical mapping, and ignored fields."""
    raw = {
        "TransactionAmt": 150.0,
        "ProductCD": "W",  # Known category
        "card1": 13926,
        "extra_unknown_column": "should_be_ignored",
    }

    df, ignored = dummy_scorer.build_feature_frame(raw)

    # Frame structure
    assert list(df.columns) == dummy_scorer.feature_order
    assert len(df) == 1
    assert df["TransactionAmt"].iloc[0] == 150.0
    assert df["card1"].iloc[0] == 13926.0
    assert np.isnan(df["addr1"].iloc[0])  # Missing feature is natively NaN
    assert df["ProductCD"].iloc[0] == "W"
    assert ignored == ["extra_unknown_column"]


def test_unseen_categorical_does_not_crash(dummy_scorer: FraudScorer):
    """Verify Rule 3.7: Unseen categories map safely to NaN without crashing."""
    raw = {
        "TransactionAmt": 50.0,
        "ProductCD": "UNKNOWN_NEW_CATEGORY",  # Not in categories
    }

    df, ignored = dummy_scorer.build_feature_frame(raw)
    assert pd.isna(df["ProductCD"].iloc[0])
    assert ignored == []


def test_predict_row_mock_booster(dummy_scorer: FraudScorer):
    """Verify end-to-end predict_row execution with mocked LightGBM booster."""
    mock_booster = MagicMock()
    mock_booster.predict.return_value = np.array([0.055])  # Review tier score
    dummy_scorer.booster = mock_booster

    resp, _ = dummy_scorer.predict_row(
        raw_features={"TransactionAmt": 99.0, "ProductCD": "C"},
        transaction_id="tx_test_42",
    )

    assert resp.transaction_id == "tx_test_42"
    assert resp.score == 0.055
    assert resp.decision == DecisionTier.REVIEW
    assert resp.thresholds.review == 0.02
    assert resp.thresholds.block == 0.4116
    assert resp.latency_ms >= 0
    assert resp.model_version == dummy_scorer.model_version


def test_latency_benchmark_under_budget(dummy_scorer: FraudScorer):
    """Verify single-transaction scoring latency satisfies sub-50 ms p95 constraint (RFC 0001)."""
    import time
    mock_booster = MagicMock()
    mock_booster.predict.return_value = np.array([0.015])
    dummy_scorer.booster = mock_booster

    payload = {"TransactionAmt": 75.0, "ProductCD": "W", "card1": 12345}
    latencies = []

    # Warmup
    for _ in range(10):
        dummy_scorer.predict_row(payload)

    # Benchmark 300 iterations
    for i in range(300):
        t0 = time.perf_counter()
        resp, _ = dummy_scorer.predict_row(payload, transaction_id=f"bench_{i}")
        latencies.append((time.perf_counter() - t0) * 1000)

    p50 = np.percentile(latencies, 50)
    p95 = np.percentile(latencies, 95)

    assert p95 < 50.0, f"p95 latency was {p95:.2f} ms (budget: < 50 ms)"
    assert p50 < 20.0, f"p50 latency was {p50:.2f} ms"




def test_missing_artifacts_raises_filenotfound(tmp_path: Path):
    """Verify fail-fast startup behavior if artifacts are missing."""
    empty_dir = tmp_path / "empty_artifacts"
    empty_dir.mkdir()

    scorer = FraudScorer(
        model_path=empty_dir / "lgbm_final.txt",
        feature_spec_path=empty_dir / "feature_spec.json",
        threshold_path=empty_dir / "threshold.json",
        lazy_load=True,
    )

    with pytest.raises(FileNotFoundError) as exc:
        scorer.load_artifacts()
    assert "Required artifacts missing" in str(exc.value)
