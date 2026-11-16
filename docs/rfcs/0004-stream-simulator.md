# RFC 0004: Stream Simulator and Replay Engine

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-16
- **Related:** [RFC 0001: Scoring Service and API Contract](0001-scoring-service-and-api-contract.md), [RFC 0003: Prediction Logging and Stats](0003-prediction-logging-and-stats.md), [RFC 0005: Drift Monitoring](0005-drift-monitoring.md), [RFC 0007: React Dashboard](0007-react-dashboard.md)

---

## 1. Summary
A controllable background replay engine of held-out test transactions through the exact same scoring pipeline as `/predict`. This generates live streaming card authorization traffic with known ground-truth labels to populate operational KPIs, drive analyst queues, and feed real-time drift monitoring.

---

## 2. Motivation
Production payment network traffic is not available in local and demo environments. Replaying chronological test records from `backend/data/stream_sample.parquet` (5,000 held-out rows with `isFraud` and `notebook_score`):
1. Exercises the real-time scoring engine under realistic throughput.
2. Persists continuous prediction telemetry for rolling statistics and drift detection.
3. Allows the React dashboard to display empirical realized precision and recall because ground-truth chargeback labels are known.

---

## 3. Goals
- **Shared Scoring Execution:** Evaluates transactions through the exact same feature engineering, LightGBM inference, threshold triage, and TreeSHAP pathways as `/predict`.
- **Runtime Flow Control:** Start, stop, and status inspection endpoints with configurable transactions-per-second pacing.
- **Chronological Label Preservation:** Replays transactions in strict `TransactionDT` order and logs them with their ground-truth labels (`isFraud`).
- **Controlled Drift Injection:** An optional, clearly labeled synthetic perturbation parameter (e.g. amount scaling) to test and demonstrate real-time drift alerts.

---

## 4. Non-goals
- Multi-node message brokers (e.g. Apache Kafka, RabbitMQ).
- Multiple concurrent simulator processes (single active run enforced).
- WebSocket or Server-Sent Events (the React dashboard polls `/stats` and `/predictions/recent`).

---

## 5. Architectural Design

### 5.1 Shared Scoring Service
To prevent logic drift between direct API calls and simulated stream events, `backend/app/service.py` provides a unified entrypoint:
`process_transaction(features, transaction_id, source, actual_label, explain_mode)`:
- Builds aligned DataFrame via `FraudScorer.build_feature_frame`.
- Executes in-memory LightGBM scoring and decision triage.
- Generates conditional TreeSHAP explanations.
- Extracts monitored drift features (RFC 0005).
- Returns prediction payload and prepared database record.

### 5.2 Micro-Batched Persistence
Direct API calls (`POST /predict`) write immediately. The stream simulator buffers scored records and flushes them to SQLite via `storage.insert_many()` every 250 ms or 50 rows (whichever occurs first) to prevent write lock contention at high replay rates.

### 5.3 Thread Execution & Drift-Free Pacing
The simulator runs as a background daemon thread (`threading.Thread`) managed with a `threading.Event` stop flag. Rate pacing uses `time.perf_counter()` against a monotonic schedule to prevent cumulative timing drift. The background runner stops cleanly on application shutdown.

---

## 6. API Specification

### 6.1 Endpoints Overview
| Method | Path | Description |
|---|---|---|
| `POST` | `/simulator/start` | Launch a streaming replay run |
| `POST` | `/simulator/stop` | Terminate the active replay run |
| `GET` | `/simulator/status` | Current state, progress, and pacing metrics |

---

### 6.2 POST /simulator/start
#### Request Payload
```json
{
  "rate_per_sec": 5,
  "loop": false,
  "start_index": 0,
  "amount_multiplier": 1.0
}
```
- `rate_per_sec` (int, default: 5, range: 1 to `SIM_MAX_RATE` [100]): Target replay frequency.
- `loop` (bool, default: false): When true, loops back to the start upon reaching row 5,000. Transaction IDs are formatted as `SIM-{pass}-{index:05d}` to maintain unique keys.
- `amount_multiplier` (float, default: 1.0): Multiplies `TransactionAmt` prior to scoring. When $\ne 1.0$, records are logged with `source = "simulator_perturbed"` to clearly demarcate synthetic drift.

Returns HTTP 409 Conflict if a simulator run is already active.

---

### 6.3 GET /simulator/status
#### Response Payload
```json
{
  "state": "running",
  "sent": 1240,
  "total": 5000,
  "rate_per_sec": 5,
  "pass": 0,
  "amount_multiplier": 1.0,
  "started_at": "2026-11-16T10:12:03Z"
}
```
Operational States: `idle`, `running`, `stopped`, `finished`.

---

### 6.4 Data Hygiene Invariants
- `isFraud` (ground truth) and `notebook_score` (validation reference) are stripped prior to model input and **never** leaked as features.
- Logged records contain `source = "simulator"` (or `"simulator_perturbed"`), `actual_label`, `transaction_dt`, and unique `transaction_id`.

---

## 7. Alternatives Considered
- **External Client Script Calling `/predict` over HTTP:** Discarded as primary mechanism due to unnecessary network/HTTP overhead and inability to control replay lifecycle from the React dashboard. Kept as a standalone load test script (`backend/scripts/replay_http.py`).
- **Exact Time-Scale Sleep using `TransactionDT` gaps:** More realistic inter-arrival distribution, but less intuitive for operational demonstrations than a constant transactions-per-second dial.

---

## 8. Test Plan and Acceptance Criteria
1. **State Machine Verification:** Transitions follow `idle` $\to$ `running` $\to$ `stopped` / `finished`.
2. **Persistence Integrity:** A 200-row simulation run produces 200 persisted rows with `source = "simulator"` and labels matching ground truth.
3. **Pacing Accuracy:** Achieved throughput at 10/s over 10 seconds is within $\pm 20\%$ of the target rate.
4. **Concurrency Guard:** Invoking `/simulator/start` while a run is active strictly returns HTTP 409 Conflict.
5. **Perturbation Tagging:** `amount_multiplier = 3.0` sets `source = "simulator_perturbed"` and yields higher fraud risk scores than the unperturbed run.
6. **Graceful Shutdown:** Application shutdown signals the simulator stop event without thread deadlocks or hanging.
