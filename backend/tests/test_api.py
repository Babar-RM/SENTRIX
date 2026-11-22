"""Integration tests for SENTRIX FastAPI endpoints."""

from unittest.mock import MagicMock

import numpy as np
import pytest
from app.explain import TreeExplainer
from app.main import app
from app.schemas import DecisionTier
from app.scoring import FraudScorer
from fastapi.testclient import TestClient


@pytest.fixture
def mock_scorer():
    """Create a mock FraudScorer instance for API route testing."""
    scorer = FraudScorer(lazy_load=True)
    scorer.feature_order = ["TransactionAmt", "ProductCD", "card1"]
    scorer.feature_set = set(scorer.feature_order)
    scorer.categorical_cols = ["ProductCD"]
    scorer.categorical_set = {"ProductCD"}
    scorer.categories = {"ProductCD": ["W", "C", "R"]}
    scorer.category_sets = {"ProductCD": {"W", "C", "R"}}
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
def client(mock_scorer):
    """TestClient fixture with mock scorer injected into app.state."""
    app.state.scorer = mock_scorer
    with TestClient(app, raise_server_exceptions=False) as test_client:
        test_client.app.state.scorer = mock_scorer
        yield test_client


def test_health_endpoint(client: TestClient):
    """Verify GET /health returns 200 and SENTRIX service details."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "SENTRIX" in data["service"]
    assert data["model_loaded"] is True
    assert data["version"] == "0.1.0"


def test_model_info_endpoint(client: TestClient):
    """Verify GET /model-info returns 200 and valid threshold configuration."""
    response = client.get("/model-info")
    assert response.status_code == 200
    data = response.json()
    assert "SENTRIX" in data["service"]
    assert data["model_version"] == "lgbm-2113-testmock"
    assert data["feature_count"] == 3
    assert data["thresholds"]["review"] == 0.02
    assert data["thresholds"]["block"] == 0.4116


def test_predict_success_approve(client: TestClient):
    """Verify successful transaction scoring for an approve-tier transaction."""
    payload = {
        "transaction_id": "tx_api_001",
        "features": {
            "TransactionAmt": 45.0,
            "ProductCD": "W",
            "card1": 13926,
            "unknown_extra_feature": "ignore_me",
        },
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["transaction_id"] == "tx_api_001"
    assert data["score"] == 0.015
    assert data["decision"] == DecisionTier.APPROVE
    assert data["thresholds"]["review"] == 0.02
    assert data["thresholds"]["block"] == 0.4116
    assert data["ignored_fields"] == ["unknown_extra_feature"]
    assert data["latency_ms"] >= 0


def test_predict_with_explain_params(client: TestClient):
    """Verify explain=true and explain=false behavior via query parameters (RFC 0002)."""
    payload = {
        "features": {
            "TransactionAmt": 45.0,
            "ProductCD": "W",
        }
    }
    # explain=false -> reasons is None
    resp_false = client.post("/predict?explain=false", json=payload)
    assert resp_false.status_code == 200
    assert resp_false.json()["reasons"] is None

    # explain=true -> reasons populated with top drivers
    resp_true = client.post("/predict?explain=true", json=payload)
    assert resp_true.status_code == 200
    reasons = resp_true.json()["reasons"]
    assert reasons is not None
    assert len(reasons) > 0
    assert "label" in reasons[0]
    assert "direction" in reasons[0]
    assert "contribution" in reasons[0]


def test_predict_missing_amount_returns_422(client: TestClient):
    """Verify that omitting TransactionAmt results in an HTTP 422 error."""
    payload = {
        "features": {
            "ProductCD": "W",
            "card1": 13926,
        }
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 422


def test_predict_negative_amount_returns_422(client: TestClient):
    """Verify that negative TransactionAmt results in an HTTP 422 error."""
    payload = {
        "features": {
            "TransactionAmt": -10.0,
        }
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 422


def test_predict_when_model_unloaded_returns_503(client: TestClient):
    """Verify 503 response if model is not loaded."""
    unloaded_scorer = FraudScorer(lazy_load=True)
    client.app.state.scorer = unloaded_scorer

    payload = {"features": {"TransactionAmt": 100.0}}
    response = client.post("/predict", json=payload)
    assert response.status_code == 503
    assert "not loaded" in response.json()["detail"]


def test_global_exception_handler_masks_stack_trace(client: TestClient):
    """Verify Rule 3.6: 500 errors return sanitized response with request_id and no stack trace."""
    # Force an unhandled exception inside predict_row
    client.app.state.scorer.predict_row = MagicMock(
        side_effect=RuntimeError("Secret database error")
    )

    payload = {"features": {"TransactionAmt": 100.0}}
    response = client.post("/predict", json=payload)
    assert response.status_code == 500
    data = response.json()
    assert data["detail"] == "Internal server error"
    assert "request_id" in data
    assert "Secret database error" not in response.text
