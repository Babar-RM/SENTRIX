"""Pydantic schemas and contract definitions for SENTRIX API endpoints."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
            raise ValueError("Field 'TransactionAmt' must be a valid number") from None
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
    latency_ms: float = Field(
        ..., description="Inference and preprocessing elapsed time in milliseconds"
    )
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


class DecisionStatsItem(BaseModel):
    """Aggregate transaction counts and rate for a decision tier."""

    count: int = Field(..., description="Transaction count")
    rate: float = Field(..., description="Proportion of total transactions")


class LatencyPercentiles(BaseModel):
    """Inference latency percentiles in milliseconds."""

    p50: float = Field(..., description="50th percentile (median) latency in ms")
    p95: float = Field(..., description="95th percentile latency in ms")
    p99: float = Field(..., description="99th percentile latency in ms")


class ScoreHistogram(BaseModel):
    """Fixed-edge risk score histogram bins and frequency counts."""

    bins: List[float] = Field(
        default=[0.0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7, 1.0],
        description="Histogram bin boundary edges",
    )
    counts: List[int] = Field(..., description="Frequency count per histogram bin")


class LabeledStats(BaseModel):
    """Evaluation metrics computed over simulated or labeled transactions."""

    n: int = Field(..., description="Count of labeled transactions")
    frauds: int = Field(..., description="Count of ground truth fraud transactions")
    flagged: int = Field(
        ..., description="Count of transactions flagged by model (review or block)"
    )
    flagged_frauds: int = Field(
        ..., description="Count of ground truth frauds captured in flagged tier"
    )
    precision: float = Field(..., description="Precision of flagged tier")
    recall: float = Field(..., description="Recall of flagged tier")


class StatsResponse(BaseModel):
    """Payload for GET /stats aggregate analytics endpoint."""

    total: int = Field(..., description="Total transactions evaluated in window")
    window_minutes: Optional[int] = Field(
        default=None,
        description="Rolling evaluation window in minutes, or null for all-time",
    )
    by_decision: Dict[str, DecisionStatsItem] = Field(
        ..., description="Counts and rates by operational tier"
    )
    amount_by_decision: Dict[str, float] = Field(
        ..., description="Total transaction monetary value processed by operational tier"
    )
    latency_ms: LatencyPercentiles = Field(..., description="Latency percentiles")
    score_histogram: ScoreHistogram = Field(..., description="Score distribution histogram")
    labeled: Optional[LabeledStats] = Field(
        default=None, description="Metrics over transactions with known labels"
    )


class RecentPredictionItem(BaseModel):
    """Individual transaction record for analyst review queue and feed."""

    id: int = Field(..., description="Auto-increment record id")
    ts_utc: str = Field(..., description="Scoring event timestamp (ISO-8601 UTC)")
    transaction_id: str = Field(..., description="Transaction identifier")
    transaction_dt: Optional[int] = Field(
        default=None, description="Dataset time offset in seconds"
    )
    amount: float = Field(..., description="Transaction monetary amount")
    score: float = Field(..., description="Calculated fraud risk score")
    decision: str = Field(..., description="Operational decision (approve, review, block)")
    latency_ms: float = Field(..., description="Inference latency in milliseconds")
    model_version: str = Field(..., description="Model version string")
    source: str = Field(..., description="Data origin ('api' or 'simulator')")
    actual_label: Optional[int] = Field(default=None, description="Ground truth label if known")
    reasons: Optional[List[ReasonItem]] = Field(
        default=None, description="SHAP feature attributions"
    )


class RecentPredictionsResponse(BaseModel):
    """Payload for GET /predictions/recent analyst feed endpoint."""

    items: List[RecentPredictionItem] = Field(
        ..., description="List of recent transaction predictions"
    )
    total: int = Field(..., description="Total rows matching query criteria")


class AdminResetResponse(BaseModel):
    """Payload for POST /admin/reset management endpoint."""

    status: str = Field("success", description="Execution status")
    cleared_rows: int = Field(..., description="Count of records cleared from database")


class SimulatorState(str, Enum):
    """Operational lifecycle state of the background streaming simulator."""

    IDLE = "idle"
    RUNNING = "running"
    STOPPED = "stopped"
    FINISHED = "finished"


class SimulatorStartRequest(BaseModel):
    """Payload to configure and initiate a stream replay run."""

    rate_per_sec: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Target replay throughput in transactions per second",
    )
    loop: bool = Field(
        default=False,
        description="Whether to loop continuously over the test stream sample",
    )
    start_index: int = Field(
        default=0,
        ge=0,
        description="Row offset to commence playback from",
    )
    amount_multiplier: float = Field(
        default=1.0,
        gt=0.0,
        description="Scale factor applied to TransactionAmt to simulate synthetic drift",
    )


class SimulatorStatusResponse(BaseModel):
    """State, progress, and pacing metrics of the stream simulator."""

    model_config = ConfigDict(populate_by_name=True)

    state: SimulatorState = Field(..., description="Current operational state")
    sent: int = Field(..., description="Count of transactions processed in current run")
    total: int = Field(..., description="Total row capacity of stream sample")
    rate_per_sec: int = Field(..., description="Target rate in transactions per second")
    pass_count: int = Field(
        0, alias="pass", description="Number of complete dataset playback passes"
    )
    amount_multiplier: float = Field(1.0, description="Active amount scale multiplier")
    started_at: Optional[str] = Field(None, description="ISO-8601 UTC timestamp of run initiation")


class DriftTier(str, Enum):
    """Operational drift status tiers (RFC 0005)."""

    OK = "ok"
    WARNING = "warning"
    ALERT = "alert"
    INSUFFICIENT_DATA = "insufficient_data"


class DriftFeatureItem(BaseModel):
    """Per-feature drift measurement using Population Stability Index."""

    name: str = Field(..., description="Feature column identifier")
    psi: float = Field(..., description="Population Stability Index value")
    level: DriftTier = Field(..., description="Feature drift tier: ok, warning, or alert")


class DriftFlagRate(BaseModel):
    """Flag rate comparison between live traffic and reference validation baseline."""

    current: float = Field(..., description="Current evaluation window review+block proportion")
    reference: float = Field(
        ..., description="Offline reference validation baseline review+block proportion"
    )


class DriftReferenceMeta(BaseModel):
    """Provenance metadata for baseline reference distributions."""

    features: str = Field(default="train", description="Dataset split used for feature baselines")
    scores: str = Field(
        default="validation", description="Dataset split used for score distribution baseline"
    )


class DriftResponse(BaseModel):
    """Response payload for GET /drift real-time health and distribution monitoring."""

    status: DriftTier = Field(..., description="Overall composite health status")
    window_size: int = Field(
        ..., description="Number of evaluated transactions in the sliding window"
    )
    score_psi: Optional[float] = Field(
        None, description="Overall risk score Population Stability Index"
    )
    flag_rate: Optional[DriftFlagRate] = Field(
        None, description="Live vs reference flagged rate comparison"
    )
    features: List[DriftFeatureItem] = Field(
        default_factory=list, description="Top predictive features evaluated for distribution drift"
    )
    reference: DriftReferenceMeta = Field(
        default_factory=DriftReferenceMeta,
        description="Reference baseline dataset split provenance",
    )
    generated_at: str = Field(
        ..., description="ISO-8601 UTC timestamp when drift assessment was calculated"
    )
