"""Unit tests for SENTRIX request and response schemas.
"""

import pytest
from pydantic import ValidationError

from app.schemas import (
    DecisionTier,
    ExplainMode,
    HealthResponse,
    ModelInfoResponse,
    PredictRequest,
    PredictResponse,
    ThresholdValues,
)


def test_predict_request_valid():
    """Verify that a valid request payload passes validation."""
    payload = {
        "transaction_id": "tx_test_01",
        "features": {
            "TransactionAmt": 125.50,
            "ProductCD": "W",
            "card1": 13926,
        },
    }
    req = PredictRequest(**payload)
    assert req.transaction_id == "tx_test_01"
    assert req.features["TransactionAmt"] == 125.50


def test_predict_request_missing_amount():
    """Verify that omitting TransactionAmt raises a validation error."""
    payload = {
        "features": {
            "ProductCD": "W",
        }
    }
    with pytest.raises(ValidationError) as exc:
        PredictRequest(**payload)
    assert "TransactionAmt" in str(exc.value)


def test_predict_request_negative_or_zero_amount():
    """Verify that non-positive TransactionAmt raises a validation error."""
    with pytest.raises(ValidationError):
        PredictRequest(features={"TransactionAmt": 0.0})

    with pytest.raises(ValidationError):
        PredictRequest(features={"TransactionAmt": -25.0})


def test_predict_request_non_numeric_amount():
    """Verify that a non-numeric string for TransactionAmt fails validation."""
    with pytest.raises(ValidationError):
        PredictRequest(features={"TransactionAmt": "invalid_number"})


def test_threshold_values():
    """Verify threshold schema."""
    t = ThresholdValues(review=0.02, block=0.4116)
    assert t.review == 0.02
    assert t.block == 0.4116


def test_decision_tier_enum():
    """Verify operational decision tiers."""
    assert DecisionTier.APPROVE == "approve"
    assert DecisionTier.REVIEW == "review"
    assert DecisionTier.BLOCK == "block"
