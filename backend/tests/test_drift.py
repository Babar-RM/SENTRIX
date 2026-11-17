"""Automated test suite for real-time drift monitoring (RFC 0005).

Verifies mathematical accuracy of Population Stability Index (PSI), identity stability,
categorical/numeric binning rules, sample threshold guards, composite tier heuristics,
and FastAPI endpoint behaviors.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.drift import (
    DriftCalculator,
    MonitoringNotConfiguredError,
    calculate_psi,
    determine_psi_tier,
)
from app.main import app
from app.schemas import DecisionTier, DriftTier
from app.scoring import FraudScorer
from app.storage import PredictionStorage


# ---------------------------------------------------------------------------
# Unit Tests: Mathematical PSI Calculation
# ---------------------------------------------------------------------------

def test_psi_hand_calculated_reference():
    """Verify PSI calculation against an analytical hand-calculated benchmark."""
    # Actual = [0.2, 0.8], Reference = [0.5, 0.5]
    # PSI = (0.2 - 0.5) * ln(0.2 / 0.5) + (0.8 - 0.5) * ln(0.8 / 0.5)
    #     = -0.3 * ln(0.4) + 0.3 * ln(1.6)
    #     = -0.3 * (-0.9162907) + 0.3 * (0.4700036)
    #     = 0.274887 + 0.141001 = 0.415888... ~ 0.4159
    actual = [0.2, 0.8]
    reference = [0.5, 0.5]
    psi = calculate_psi(actual, reference)
    expected = (-0.3 * math.log(0.4)) + (0.3 * math.log(1.6))
    assert math.isclose(psi, expected, abs_tol=1e-4)
    assert round(psi, 4) == 0.4159


def test_psi_identity_stability():
    """Verify that identical actual and reference distributions yield PSI == 0.00."""
    props = [0.1, 0.2, 0.3, 0.15, 0.25]
    psi = calculate_psi(props, props)
    assert psi == 0.0


def test_psi_flooring_prevents_zero_division():
    """Verify that zero components are safely floored at 1e-4 without crashing."""
    actual = [0.0, 1.0]
    reference = [0.5, 0.5]
    # Should not raise ZeroDivisionError or ValueError
    psi = calculate_psi(actual, reference)
    assert psi > 0.0
    assert math.isfinite(psi)


def test_psi_vector_mismatch_raises():
    """Verify ValueError when actual and reference lengths differ."""
    with pytest.raises(ValueError, match="identical length"):
        calculate_psi([0.5, 0.5], [0.3, 0.3, 0.4])


# ---------------------------------------------------------------------------
# Unit Tests: Binning and Categorical/Numeric Rules
# ---------------------------------------------------------------------------

def test_categorical_binning_handles_unseen_and_missing():
    """Verify categorical binning assigns unseen values to 'other' and nulls to 'missing'."""
    calc = DriftCalculator.__new__(DriftCalculator)
    top_categories = ["W", "C", "R"]

    # Values: 2 "W", 1 "C", 1 unseen "XYZ", 1 None, 1 "nan", 1 empty string
    values = ["W", "W", "C", "XYZ", None, "nan", "  "]
    # Expected buckets: W:2, C:1, R:0, other:1, missing:3
    counts = calc._bin_categorical_values(values, top_categories)
    assert counts == [2, 1, 0, 1, 3]


def test_numeric_binning_handles_missing_and_bounds():
    """Verify numeric binning assigns outliers and missing values to appropriate buckets."""
    calc = DriftCalculator.__new__(DriftCalculator)
    bin_edges = [0.0, 10.0, 50.0, 100.0]  # 3 intervals: [0, 10), [10, 50), [50, 100]

    values = [-5.0, 5.0, 20.0, 150.0, None, np.nan, "bad_num"]
    # [-5.0] -> interval 0 (< 0.0)
    # [5.0]  -> interval 0 ([0, 10))
    # [20.0] -> interval 1 ([10, 50))
    # [150.0]-> interval 2 (>= 100.0)
    # [None, np.nan, "bad_num"] -> missing bucket
    counts = calc._bin_numeric_values(values, bin_edges, count_missing=True)
    assert counts == [2, 1, 1, 3]


# ---------------------------------------------------------------------------
# Integration Tests: DriftCalculator Lifecycle & Heuristics
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_storage_with_data(tmp_path: Path):
    """Seed a test SQLite database with controlled prediction records."""
    db_file = tmp_path / "test_drift.db"
    storage = PredictionStorage(db_file)

    def seed_records(count: int, amount_scale: float = 1.0, score_val: float = 0.015):
        records = []
        for i in range(count):
            amt = float(50.0 * amount_scale)
            decision = "approve" if score_val < 0.02 else ("block" if score_val >= 0.4116 else "review")
            monitor_data = {
                "TransactionAmt": amt,
                "ProductCD": "W" if i % 2 == 0 else "C",
                "card1": 13926,
            }
            records.append(
                {
                    "ts_utc": "2026-11-17T12:00:00Z",
                    "transaction_id": f"TX-{i:05d}",
                    "transaction_dt": 86400,
                    "amount": amt,
                    "score": score_val,
                    "decision": decision,
                    "latency_ms": 1.2,
                    "model_version": "test-v1",
                    "source": "api",
                    "actual_label": None,
                    "reasons": None,
                    "monitor_data": monitor_data,
                }
            )
        storage.insert_many(records)

    return storage, seed_records


def test_drift_insufficient_data_guard(tmp_path: Path, mock_storage_with_data):
    """Verify that sample size < 300 returns status 'insufficient_data' (RFC 0005)."""
    storage, seed = mock_storage_with_data
    seed(count=150)  # Below 300 threshold

    drift_calc = DriftCalculator(storage=storage)
    res = drift_calc.calculate_drift(window=1000)

    assert res.status == DriftTier.INSUFFICIENT_DATA
    assert res.window_size == 150
    assert res.score_psi is None
    assert res.flag_rate is None


def test_drift_detection_amount_multiplier_triggers_alert(tmp_path: Path, mock_storage_with_data):
    """Verify that 3x perturbed transaction amounts trigger ALERT status on TransactionAmt."""
    storage, seed = mock_storage_with_data
    # 350 transactions with huge 10x amount perturbation
    seed(count=350, amount_scale=15.0, score_val=0.01)

    drift_calc = DriftCalculator(storage=storage)
    res = drift_calc.calculate_drift(window=1000)

    assert res.window_size == 350
    assert res.status in (DriftTier.WARNING, DriftTier.ALERT)

    # Check TransactionAmt feature item
    amt_item = next((item for item in res.features if item.name == "TransactionAmt"), None)
    assert amt_item is not None
    assert amt_item.level == DriftTier.ALERT
    assert amt_item.psi > 0.25


def test_drift_tier_heuristics():
    """Verify composite status evaluation rules (RFC 0005 Section 5.3)."""
    assert determine_psi_tier(0.04) == DriftTier.OK
    assert determine_psi_tier(0.15) == DriftTier.WARNING
    assert determine_psi_tier(0.35) == DriftTier.ALERT


def test_drift_caching_returns_identical_within_ttl(tmp_path: Path, mock_storage_with_data):
    """Verify in-memory caching respects TTL."""
    storage, seed = mock_storage_with_data
    seed(count=350)

    drift_calc = DriftCalculator(storage=storage, cache_ttl_sec=10)
    res1 = drift_calc.calculate_drift(window=500)
    res2 = drift_calc.calculate_drift(window=500)

    assert res1.generated_at == res2.generated_at


def test_drift_graceful_degradation_missing_artifacts(tmp_path: Path):
    """Verify that missing reference stats files raise MonitoringNotConfiguredError."""
    fake_ref = tmp_path / "non_existent_ref.json"
    fake_feat = tmp_path / "non_existent_feat.json"

    drift_calc = DriftCalculator(
        reference_stats_path=fake_ref,
        monitored_features_path=fake_feat,
    )
    assert not drift_calc.is_configured
    with pytest.raises(MonitoringNotConfiguredError):
        drift_calc.calculate_drift()


# ---------------------------------------------------------------------------
# API Endpoint Integration Tests: GET /drift
# ---------------------------------------------------------------------------

@pytest.fixture
def api_client(tmp_path: Path):
    """TestClient configured with in-memory SQLite storage and valid drift calculator."""
    db_file = tmp_path / "api_test.db"
    storage = PredictionStorage(db_file)

    # Pre-seed 350 records to satisfy min_sample_size
    records = []
    for i in range(350):
        records.append(
            {
                "ts_utc": "2026-11-17T12:00:00Z",
                "transaction_id": f"TX-API-{i:05d}",
                "transaction_dt": 86400,
                "amount": 45.0,
                "score": 0.015,
                "decision": "approve",
                "latency_ms": 1.0,
                "model_version": "test-v1",
                "source": "api",
                "actual_label": None,
                "reasons": None,
                "monitor_data": {"TransactionAmt": 45.0, "ProductCD": "W"},
            }
        )
    storage.insert_many(records)

    app.state.storage = storage
    app.state.drift_calc = DriftCalculator(storage=storage)

    with TestClient(app, raise_server_exceptions=False) as test_client:
        test_client.app.state.storage = storage
        test_client.app.state.drift_calc = DriftCalculator(storage=storage)
        yield test_client


def test_get_drift_endpoint_success(api_client: TestClient):
    """Verify GET /drift returns HTTP 200 with complete RFC 0005 payload."""
    response = api_client.get("/drift?window=500")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] in ("ok", "warning", "alert")
    assert data["window_size"] == 350
    assert "score_psi" in data
    assert "flag_rate" in data
    assert data["flag_rate"]["reference"] == 0.0582
    assert len(data["features"]) > 0
    assert data["reference"]["features"] == "train"
    assert data["reference"]["scores"] == "validation"
    assert "generated_at" in data


def test_get_drift_unconfigured_returns_503(api_client: TestClient):
    """Verify GET /drift returns HTTP 503 when reference stats are unconfigured."""
    unconfigured_calc = DriftCalculator(
        reference_stats_path=Path("/tmp/missing_ref.json"),
        monitored_features_path=Path("/tmp/missing_feat.json"),
    )
    api_client.app.state.drift_calc = unconfigured_calc

    response = api_client.get("/drift")
    assert response.status_code == 503
    assert response.json()["detail"] == "monitoring_not_configured"
