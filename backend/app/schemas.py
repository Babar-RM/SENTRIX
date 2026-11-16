"""Pydantic schemas and contract definitions for SENTRIX API endpoints.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class ExplainMode(str, Enum):
    """Explainability generation mode for scoring requests."""
    AUTO = "auto"
    TRUE = "true"
    FALSE = "false"


class DecisionTier(str, Enum):
    """Operational decision tier determined from model risk score."""
    APPROVE = "approve"
    REVIEW = "review"
    BLOCK = "block"


class ThresholdValues(BaseModel):
    """Active operating thresholds for operational tier mapping."""
    review: float = Field(..., description="Operating threshold for review tier")
    block: float = Field(..., description="Operating threshold for direct decline tier")


class ReasonItem(BaseModel):
    """Feature attribution explanation detail for flagged transactions."""
    feature: str = Field(..., description="Raw column name from dataset")
    label: str = Field(..., description="Human-readable feature description")
    value: Any = Field(..., description="Observed input value or 'missing'")
    contribution: float = Field(..., description="TreeSHAP attribution in log-odds space")
    direction: Literal["raises_risk", "lowers_risk"] = Field(
        ..., description="Direction of contribution towards risk"
    )


class PredictRequest(BaseModel):
    """Payload for POST /predict scoring requests."""
    transaction_id: Optional[str] = Field(
        default=None,
        description="Client transaction identifier. Generated automatically if omitted.",
        examples=["T-1001"],
    )
    features: Dict[str, Any] = Field(
        ...,
        description="Flat mapping of IEEE-CIS feature columns and values.",
        examples=[
            {
                "TransactionAmt": 59.0,
                "TransactionDT": 86400,
                "ProductCD": "W",
                "card1": 13926,
                "P_emaildomain": "gmail.com",
            }
        ],
    )

    @field_validator("features")
    @classmethod
    def validate_features(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(v, dict):
            raise ValueError("features must be a dictionary")
        if "TransactionAmt" not in v or v["TransactionAmt"] is None:
            raise ValueError("Field 'TransactionAmt' is required in features")
        try:
            amt = float(v["TransactionAmt"])
        except (ValueError, TypeError):
            raise ValueError("Field 'TransactionAmt' must be a valid number")
        if amt <= 0:
            raise ValueError("Field 'TransactionAmt' must be greater than 0")
        return v


class PredictResponse(BaseModel):
    """Standardized response payload for transaction scoring."""
    transaction_id: str = Field(..., description="Transaction identifier")
    score: float = Field(..., description="Continuous risk score in range [0, 1]")
    decision: DecisionTier = Field(..., description="Operational decision tier")
    thresholds: ThresholdValues = Field(..., description="Active decision thresholds")
    model_version: str = Field(..., description="Identifier and hash of active LightGBM booster")
    latency_ms: float = Field(..., description="Inference and preprocessing elapsed time in milliseconds")
    ignored_fields: List[str] = Field(
        default_factory=list,
        description="List of submitted feature fields not present in feature specification",
    )
    reasons: Optional[List[ReasonItem]] = Field(
        default=None,
        description="Top-k feature drivers for flagged transactions (if requested/enabled)",
    )


class HealthResponse(BaseModel):
    """Payload for GET /health readiness check."""
    status: str = Field("healthy", description="Service health indicator")
    service: str = Field("SENTRIX Fraud Detection Engine", description="Application service name")
    model_loaded: bool = Field(..., description="Whether the LightGBM model is initialized")
    version: str = Field(..., description="Service version")


class CostComparisonItem(BaseModel):
    """Financial utility comparison at a specific manual review cost."""
    review_cost_usd: float = Field(..., alias="review_cost_$")
    saved_fixed_pct: float = Field(..., alias="saved_fixed_%")
    saved_amount_pct: float = Field(..., alias="saved_amount_%")


class ModelInfoResponse(BaseModel):
    """Payload for GET /model-info metadata inspection."""
    service: str = Field("SENTRIX Fraud Detection Engine", description="Application service name")
    model_version: str = Field(..., description="Active model identifier")
    feature_count: int = Field(..., description="Total expected features")
    categorical_count: int = Field(..., description="Count of categorical features")
    numeric_count: int = Field(..., description="Count of numeric features")
    thresholds: ThresholdValues = Field(..., description="Operating decision thresholds")
    test_metrics: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Offline validated test metrics and cost utility comparisons",
    )
