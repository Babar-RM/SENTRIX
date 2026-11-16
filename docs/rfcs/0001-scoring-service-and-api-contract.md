# RFC 0001: Scoring Service and API Contract

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-15
- **Related:** [RFC 0002: Per-Transaction Explanations](0002-per-transaction-explanations.md), [RFC 0003: Prediction Logging and Stats](0003-prediction-logging-and-stats.md)

---

## 1. Summary
A production-grade, low-latency FastAPI service that loads the trained LightGBM model once at startup and scores one card transaction per incoming request. It outputs a continuous risk score, maps the score to an operational decision (`approve`, `review`, or `block`), and reports latency.

---

## 2. Motivation
The final LightGBM model achieves a test PR-AUC of **0.555** and ROC-AUC of **0.903** on the held-out IEEE-CIS dataset. To serve this model in a real-time card authorization pipeline:
1. Online inference must reproduce offline notebook predictions exactly (max absolute difference $\le 10^{-6}$).
2. In-process scoring must satisfy strict sub-50 ms p95 latency constraints.
3. Decision thresholds must be dynamically decoupleable from model weights via external configuration (`threshold.json`).
4. Input validation and serialization must be strictly typed to safely interface with client systems and the React dashboard.

---

## 3. Goals
- **Parity Guarantee:** Scoring strictly replicates notebook outputs (max abs diff $\le 10^{-6}$).
- **Latency Budget:** Single-transaction p95 scoring latency $< 50\text{ ms}$ (unexplained path).
- **Decoupled Policies:** Thresholds and decision mapping are read exclusively from `backend/artifacts/threshold.json`.
- **Typed Contract:** Strict Pydantic schemas validating client inputs and formatting API responses.
- **Fail-Fast Initialization:** Validation of all required artifact files at startup.

---

## 4. Non-goals
- Client authentication and API key management (handled by API gateway/reverse proxy).
- Multi-row batch scoring endpoint (stream replay handles transactions one by one).
- Zero-downtime hot model reloading without service restart.
- Probability calibration (scores represent relative risk, not calibrated posterior probabilities).

---

## 5. Architectural Design

### 5.1 Module Structure
- `backend/app/config.py`: Environment configuration and filesystem paths.
- `backend/app/schemas.py`: Pydantic request/response models.
- `backend/app/scoring.py`: `FraudScorer` encapsulating artifact loading, categorical mapping, DataFrame alignment, and inference.
- `backend/app/main.py`: FastAPI application, lifespan context manager, route handlers, error handlers, and CORS setup.

### 5.2 Startup Lifecycle
A FastAPI `lifespan` handler initializes `FraudScorer` on application startup:
1. Validates presence of `lgbm_final.txt`, `feature_spec.json`, and `threshold.json`.
2. Computes the SHA256 checksum of `lgbm_final.txt` to construct `model_version` (`lgbm-{best_iteration}-{sha256[:8]}`).
3. Loads the LightGBM booster into memory.
4. If any artifact is missing or corrupted, startup aborts immediately with a descriptive fatal error log.

---

## 6. API Specification

### 6.1 Endpoints Overview
| Method | Path | Description |
|---|---|---|
| `POST` | `/predict` | Score a single incoming transaction |
| `GET` | `/health` | Service liveness, readiness, and model status |
| `GET` | `/model-info` | Model metadata, feature dimensions, thresholds, and offline test metrics |

---

### 6.2 POST /predict

#### Query Parameters
- `explain` (`enum: auto, true, false`, default: `auto`): Control explanation generation (defined in [RFC 0002](0002-per-transaction-explanations.md)).

#### Request Body
```json
{
  "transaction_id": "T-1001",
  "features": {
    "TransactionAmt": 59.0,
    "TransactionDT": 86400,
    "ProductCD": "W",
    "card1": 13926,
    "P_emaildomain": "gmail.com"
  }
}
```

**Field Rules:**
- `features` is a dictionary keyed by raw dataset column names specified in `feature_spec.json`.
- `TransactionAmt` is **required** and must be a positive float ($> 0$).
- All other 431 feature fields are optional. Missing or `null` values are treated natively as NaN.
- Unknown feature keys are silently ignored for scoring and listed in `ignored_fields`.
- Unseen categorical values are encoded as NaN (missing category) without raising exceptions.
- `transaction_id` is optional; if omitted, the service generates a UUIDv4 string.

#### Response Body
```json
{
  "transaction_id": "T-1001",
  "score": 0.0312,
  "decision": "review",
  "thresholds": {
    "review": 0.02,
    "block": 0.4116
  },
  "model_version": "lgbm-2113-a1b2c3d4",
  "latency_ms": 7.4,
  "ignored_fields": [],
  "reasons": null
}
```

---

### 6.3 Decision Rules
| Risk Score Range | Decision Action | Operational Meaning |
|---|---|---|
| $\text{score} \ge \text{block\_threshold}$ ($0.4116$) | `block` | High risk; immediate transaction decline |
| $\text{review\_threshold} \le \text{score} < \text{block\_threshold}$ | `review` | Medium risk; routed to fraud analyst review queue |
| $\text{score} < \text{review\_threshold}$ ($0.02$) | `approve` | Low risk; automated real-time approval |

> **Important:** The score is a monotonic **risk score**, not an empirical probability. Validation demonstrates that uncalibrated model scores underestimate the empirical fraud rate by approximately $4\times\text{--}8\times$. Client applications and dashboards must never display this value as a probability percentage.

---

### 6.4 Error Handling & Hygiene
- **422 Unprocessable Entity:** Input payload schema violation (e.g. missing `TransactionAmt`, negative amount).
- **500 Internal Server Error:** Unhandled runtime exception. Returns an opaque error payload `{ "detail": "Internal server error", "request_id": "<uuid>" }`. Detailed tracebacks are logged exclusively to stderr, never leaked to the client.
- **CORS:** Configurable via `CORS_ORIGINS` environment variable (defaults to `http://localhost:5173`).

---

## 7. Alternatives Considered
- **Treelite / ONNX Runtime:** While ONNX/Treelite can reduce latency further, baseline LightGBM C++ inference comfortably achieves $< 10\text{ ms}$ for single-row inference. Avoiding unnecessary C runtime dependencies keeps deployments stable.
- **Flask / Bottle:** Discarded due to lack of native async lifespan, typed Pydantic validation, and OpenAPI documentation.

---

## 8. Risks and Mitigations
- **Feature Alignment Drift:** Addressed by creating a golden parity test (`backend/scripts/check_parity.py`) comparing scores on a 5,000-row sample against notebook predictions.
- **Pandas Single-Row Overhead:** If DataFrame construction proves to be a bottleneck, pre-allocated numpy arrays or direct dictionary indexing can be introduced without modifying public interfaces.

---

## 9. Test Plan and Acceptance Criteria
1. **Parity Check:** On the 5,000-row `stream_sample.parquet`, max absolute score difference $\le 10^{-6}$ with 0 failures.
2. **Schema Validation:**
   - Missing or non-positive `TransactionAmt` returns HTTP 422.
   - Unknown feature keys return HTTP 200 with keys listed in `ignored_fields`.
   - Unknown categorical levels do not throw errors and are scored safely as NaN.
3. **Threshold Boundaries:** Tests verifying exact boundary conditions ($0.019999 \to \text{approve}$, $0.020000 \to \text{review}$, $0.411600 \to \text{block}$).
4. **Latency Benchmark:** Synthetic load test of 300 sequential requests logging p50 and p95 latency.
5. **Metadata Inspection:** `/health` and `/model-info` return valid status, dimensions, and threshold values.
