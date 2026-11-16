# RFC 0003: Prediction Logging and Stats Service

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-15
- **Related:** [RFC 0001: Scoring Service and API Contract](0001-scoring-service-and-api-contract.md), [RFC 0002: Per-Transaction Explanations](0002-per-transaction-explanations.md), [RFC 0004: Stream Simulator (Planned)](README.md), [RFC 0005: Drift Monitoring (Planned)](README.md)

---

## 1. Summary
A lightweight, fault-tolerant persistence and analytics layer utilizing SQLite in WAL mode. Logs every transaction scoring event without blocking inference, supports the real-time React dashboard with aggregate statistics and recent feeds, and stores historical score distributions for future drift monitoring.

---

## 2. Motivation
An operational fraud detection platform requires continuous observability:
1. Operations and risk analysts need live statistics: transaction throughput, approval/review/block rates, total amount under review, and latency percentiles.
2. The review queue UI requires a paginated feed of flagged transactions with reasons.
3. Subsequent drift monitoring ([RFC 0005](README.md)) requires logged score and feature distributions over configurable time windows.
4. Logging failures (e.g. disk full, lock contention) must **never** degrade or fail live transaction scoring.

---

## 3. Goals
- **Best-Effort Async/Resilient Logging:** A failure in the persistence layer must never cause an HTTP 500 on `/predict`.
- **Zero-Dependency Architecture:** Standard library `sqlite3` with WAL mode enabled to ensure high concurrent read throughput.
- **Efficient Aggregations:** Rapid computation of KPIs, percentiles, and score histograms over rolling time windows.
- **Demo / State Reset:** Controlled test reset endpoint for development and live demonstration workflows.

---

## 4. Non-goals
- Multi-node enterprise distributed databases (e.g., PostgreSQL/Cassandra) — unnecessary for single-instance demo/simulator.
- Full 432-column raw payload logging (wasteful of storage; monitored features logged selectively in RFC 0005).
- Delayed label resolution pipeline (chargebacks are simulated offline or replayed via the simulator).

---

## 5. Architectural Design

### 5.1 Storage Architecture
- Database path: `backend/runtime/predictions.db` (git-ignored).
- Engine: Standard library `sqlite3` using Write-Ahead Logging (`PRAGMA journal_mode=WAL;`).
- Module: `backend/app/storage.py` and `backend/app/stats.py`.

### 5.2 Schema Specification: Table `predictions`
| Column Name | SQLite Type | Nullable | Description / Usage |
|---|---|---|---|
| `id` | `INTEGER` | `NO` | Primary Key, Auto-increment |
| `ts_utc` | `TEXT` | `NO` | ISO-8601 UTC timestamp of scoring event |
| `transaction_id` | `TEXT` | `NO` | Transaction identifier (client-supplied or UUID) |
| `transaction_dt` | `INTEGER` | `YES` | Dataset time offset (seconds) for stream replay synchronization |
| `amount` | `REAL` | `NO` | Transaction amount (`TransactionAmt`) |
| `score` | `REAL` | `NO` | LightGBM risk score $[0, 1]$ |
| `decision` | `TEXT` | `NO` | Operational decision (`approve`, `review`, `block`) |
| `latency_ms` | `REAL` | `NO` | Server-side scoring latency in milliseconds |
| `model_version` | `TEXT` | `NO` | Active model version string |
| `source` | `TEXT` | `NO` | Origin tag: `"api"` or `"simulator"` |
| `actual_label` | `INTEGER` | `YES` | Ground truth label ($0$ or $1$) if provided by simulator |
| `reasons_json` | `TEXT` | `YES` | JSON-serialized SHAP reasons (from RFC 0002) |
| `monitor_json` | `TEXT` | `YES` | JSON-serialized feature values for drift tracking (RFC 0005) |

**Indexes:**
- `CREATE INDEX idx_predictions_ts ON predictions(ts_utc);`
- `CREATE INDEX idx_predictions_decision ON predictions(decision);`
- `CREATE INDEX idx_predictions_source ON predictions(source);`

### 5.3 Write Safety
Scoring completes first, returning the prediction response. Logging occurs synchronously or via FastAPI `BackgroundTasks`. The logging operation is wrapped in a dedicated `try/except` block: any database exception is logged via Python's standard `logging` module to stderr, and the client response is returned untouched.

---

## 6. API Specification

### 6.1 Endpoints Overview
| Method | Path | Description |
|---|---|---|
| `GET` | `/stats` | Aggregated KPIs, throughput, latency percentiles, and score distributions |
| `GET` | `/predictions/recent` | Chronological feed of recent transactions, filterable by decision |
| `POST` | `/admin/reset` | Truncate logged predictions (gated by environment flag) |

---

### 6.2 GET /stats
#### Query Parameters
- `window_minutes` (optional integer): If omitted, aggregates over all logged history.

#### Response Body
```json
{
  "total": 1250,
  "window_minutes": 60,
  "by_decision": {
    "approve": { "count": 1170, "rate": 0.936 },
    "review":  { "count": 55,   "rate": 0.044 },
    "block":   { "count": 25,   "rate": 0.020 }
  },
  "amount_by_decision": {
    "approve": 124350.50,
    "review": 14210.00,
    "block": 8920.00
  },
  "latency_ms": {
    "p50": 6.8,
    "p95": 14.2,
    "p99": 32.5
  },
  "score_histogram": {
    "bins": [0.0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7, 1.0],
    "counts": [820, 210, 140, 35, 15, 10, 10, 7, 3]
  },
  "labeled": {
    "n": 500,
    "frauds": 18,
    "flagged": 32,
    "flagged_frauds": 12,
    "precision": 0.375,
    "recall": 0.667
  }
}
```

---

### 6.3 GET /predictions/recent
#### Query Parameters
- `limit` (int, default: 50, max: 200): Maximum rows to return.
- `decision` (optional string): Filter by `approve`, `review`, or `block`.
- `since_id` (optional int): Fetch only records with `id > since_id` for efficient client-side polling.

---

### 6.4 POST /admin/reset
- Clears the `predictions` table and reclaims WAL space.
- Protected by environment variable `ALLOW_ADMIN_RESET=1`. Returns HTTP 403 Forbidden if unset or `0`.

---

## 7. Test Plan and Acceptance Criteria
1. **Aggregations Parity:** Populate 1,000 synthetic rows in SQLite; `/stats` calculations (counts, sums, percentiles) match Pandas / NumPy computations.
2. **Resilience Test:** Set the SQLite database file to read-only (`chmod 444`); verify `/predict` continues to return HTTP 200 while logging a warning.
3. **Reset Security:** Verify `/admin/reset` returns HTTP 403 by default and executes successfully only when `ALLOW_ADMIN_RESET=1`.
4. **Polling Functionality:** Verify `since_id` correctly returns only incremental new records.
5. **Persistence Across Restarts:** Verify data remains intact across service shutdown and restart.
