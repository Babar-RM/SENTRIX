"""SENTRIX - Real-Time Financial Fraud Detection Engine.
FastAPI application, lifespan management, routes, and middleware.
"""

from __future__ import annotations

import logging
import sys
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.schemas import (
    ExplainMode,
    HealthResponse,
    ModelInfoResponse,
    PredictRequest,
    PredictResponse,
)
from app.scoring import FraudScorer

# Configure structured logging for SENTRIX
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("sentrix.api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager: loads artifacts on startup, cleans up on shutdown."""
    logger.info("Initializing %s...", settings.PROJECT_NAME)
    existing_scorer = getattr(app.state, "scorer", None)
    if existing_scorer and getattr(existing_scorer, "is_loaded", False):
        logger.info("Pre-initialized scorer detected.")
    else:
        try:
            scorer = FraudScorer()
            app.state.scorer = scorer
            logger.info("Model artifacts loaded. SENTRIX ready for real-time scoring.")
        except Exception as exc:
            logger.warning(
                "Could not load production artifacts at startup (%s). Initializing lazy scorer.",
                exc,
            )
            app.state.scorer = FraudScorer(lazy_load=True)

    yield

    logger.info("Shutting down %s...", settings.PROJECT_NAME)


app = FastAPI(
    title=settings.PROJECT_NAME,
    description=(
        "Production-grade, sub-50 ms real-time card fraud scoring and decision engine. "
        "Evaluated on the IEEE-CIS Fraud Detection benchmark with dual-threshold triage "
        "(approve, review, block) and TreeSHAP attribution."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Configure Cross-Origin Resource Sharing (CORS) for dashboard integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Shield clients from raw internal server stack traces per SENTRIX security rules."""
    req_id = f"err_{uuid.uuid4().hex[:12]}"
    logger.error("Unhandled exception [request_id=%s] on %s: %s", req_id, request.url.path, exc, exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error", "request_id": req_id},
    )


@app.get("/health", response_model=HealthResponse, tags=["Observability"])
def get_health(request: Request) -> HealthResponse:
    """Liveness probe and artifact readiness inspection."""
    scorer: Optional[FraudScorer] = getattr(request.app.state, "scorer", None)
    is_loaded = scorer.is_loaded if scorer else False
    return HealthResponse(
        status="healthy",
        service=settings.PROJECT_NAME,
        model_loaded=is_loaded,
        version="0.1.0",
    )


@app.get("/model-info", response_model=ModelInfoResponse, tags=["Model Governance"])
def get_model_info(request: Request) -> ModelInfoResponse:
    """Retrieve active model provenance, feature counts, and operational thresholds."""
    scorer: Optional[FraudScorer] = getattr(request.app.state, "scorer", None)
    if not scorer or not scorer.is_loaded:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model is not yet loaded into memory.",
        )
    return scorer.get_model_info()


@app.post(
    "/predict",
    response_model=PredictResponse,
    status_code=status.HTTP_200_OK,
    tags=["Real-Time Scoring"],
)
def predict_transaction(
    request: Request,
    payload: PredictRequest,
    explain: ExplainMode = Query(
        default=ExplainMode.AUTO,
        description="Explainability mode: 'auto' (explain flagged), 'true', or 'false'",
    ),
) -> PredictResponse:
    """Score an incoming card transaction in real time.

    - Validates presence and positivity of `TransactionAmt`.
    - Handles missing features and unseen categorical levels natively.
    - Evaluates LightGBM decision tree ensemble under sub-50 ms budget.
    - Maps score to operational tier: approve, review, or block.
    """
    scorer: Optional[FraudScorer] = getattr(request.app.state, "scorer", None)
    if not scorer or not scorer.is_loaded:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FraudScorer model is not loaded. Ensure artifacts exist in backend/artifacts/.",
        )

    response, _ = scorer.predict_row(
        raw_features=payload.features,
        transaction_id=payload.transaction_id,
        explain_mode=explain,
    )
    return response
