"""Integration tests for analytics, recent feeds, and admin management endpoints (RFC 0003).
"""

from pathlib import Path
from unittest.mock import MagicMock
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.explain import TreeExplainer
from app.main import app
from app.schemas import DecisionTier
from app.scoring import FraudScorer
from app.stats import StatsCalculator
from app.storage import PredictionStorage


@pytest.fixture
def mock_scorer():
    """Create a mock FraudScorer instance for API route testing."""
    scorer = FraudScorer(lazy_load=True)
    scorer.feature_order = ["TransactionAmt", "ProductCD", "card1"]
    scorer.feature_set = set(scorer.feature_order)
    scorer.categorical_cols = ["ProductCD"]
    scorer.categorical_set = {"ProductCD"}
    scorer.categories = {"ProductCD": ["W", "C"]}
    scorer.category_sets = {"ProductCD": {"W", "C"}}
    scorer.numeric_cols = ["TransactionAmt", "card1"]
    scorer.review_threshold = 0.02
    scorer.block_threshold = 0.4116
    scorer.best_iteration = 2113
    scorer.model_version = "lgbm-2113-testmock"
    scorer._is_loaded = True

    mock_booster = MagicMock()
    mock_booster.predict.side_effect = lambda df, pred_contrib=False: (
        np.array([[0.3, -0.1, 0.2, -2.5]]) if pred_contrib else np.array([0.015])
    )
    scorer.booster = mock_booster
    scorer.explainer = TreeExplainer(mock_booster, scorer.feature_order)
    return scorer


@pytest.fixture
def test_app(tmp_path: Path, mock_scorer):
    """TestClient configured with isolated SQLite database and mock scorer."""
    db_file = tmp_path / "api_test.db"
    storage = PredictionStorage(db_file)
    stats_calc = StatsCalculator(db_file)

    app.state.scorer = mock_scorer
    app.state.storage = storage
    app.state.stats_calc = stats_calc

    with TestClient(app, raise_server_exceptions=False) as client:
        client.app.state.scorer = mock_scorer
        client.app.state.storage = storage
        client.app.state.stats_calc = stats_calc
        yield client


def test_get_stats_empty_and_populated(test_app: TestClient):
    """Verify GET /stats returns valid schema for empty and populated states."""
    # 1. Empty state
    resp = test_app.get("/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert "approve" in data["by_decision"]
    assert data["latency_ms"]["p50"] == 0.0

    # 2. Score a transaction via /predict
    payload = {
        "transaction_id": "tx_stats_001",
        "features": {"TransactionAmt": 150.0, "ProductCD": "W", "card1": 12345},
    }
    pred_resp = test_app.post("/predict", json=payload)
    assert pred_resp.status_code == 200

    # 3. Check /stats updated
    resp2 = test_app.get("/stats")
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["total"] == 1
    assert data2["by_decision"]["approve"]["count"] == 1
    assert data2["amount_by_decision"]["approve"] == 150.0


def test_get_recent_predictions_feed(test_app: TestClient):
    """Verify GET /predictions/recent returns populated feed and filters."""
    # Post two predictions
    test_app.post(
        "/predict",
        json={"transaction_id": "tx_feed_1", "features": {"TransactionAmt": 50.0}},
    )
    test_app.post(
        "/predict",
        json={"transaction_id": "tx_feed_2", "features": {"TransactionAmt": 75.0}},
    )

    resp = test_app.get("/predictions/recent?limit=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2
    assert data["items"][0]["transaction_id"] == "tx_feed_2"  # Newest first

    # Polling with since_id
    since_resp = test_app.get("/predictions/recent?since_id=1")
    assert since_resp.status_code == 200
    assert since_resp.json()["total"] == 1
    assert since_resp.json()["items"][0]["transaction_id"] == "tx_feed_2"


def test_admin_reset_security_and_execution(test_app: TestClient):
    """Verify POST /admin/reset is forbidden by default and executes when enabled."""
    test_app.post(
        "/predict",
        json={"transaction_id": "tx_reset_1", "features": {"TransactionAmt": 25.0}},
    )

    # By default, ALLOW_ADMIN_RESET is False -> 403 Forbidden
    settings.ALLOW_ADMIN_RESET = False
    resp_forbidden = test_app.post("/admin/reset")
    assert resp_forbidden.status_code == 403
    assert "disabled" in resp_forbidden.json()["detail"].lower()

    # Enable ALLOW_ADMIN_RESET -> 200 OK
    settings.ALLOW_ADMIN_RESET = True
    try:
        resp_success = test_app.post("/admin/reset")
        assert resp_success.status_code == 200
        assert resp_success.json()["status"] == "success"
        assert resp_success.json()["cleared_rows"] == 1

        # Check database is now empty
        check_empty = test_app.get("/stats")
        assert check_empty.json()["total"] == 0
    finally:
        # Reset security setting back to default
        settings.ALLOW_ADMIN_RESET = False
