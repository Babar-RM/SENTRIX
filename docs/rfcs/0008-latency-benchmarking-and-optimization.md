# RFC 0008: Latency Benchmarking and Serving Optimization

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-16
- **Related:** [RFC 0001: Scoring Service](0001-scoring-service-and-api-contract.md), [RFC 0002: TreeSHAP Explanations](0002-per-transaction-explanations.md)

---

## 1. Summary
Establishes a rigorous, reproducible latency benchmarking suite for SENTRIX, publishes empirical latency baselines under `reports/latency.md`, and specifies an ordered optimization ladder to satisfy the sub-50 ms p95 single-transaction constraint without compromising score parity.

---

## 2. Motivation
Real-time card scoring mandates predictable, low-tail latency budgets to avoid cardholder checkout timeouts. The platform targets single-transaction p95 scoring latency under $50\text{ ms}$ (Rule 3.5). Optimization must be strictly empirical, measured against explicit hardware baselines, and proven never to violate the $\le 10^{-6}$ numerical parity guarantee.

---

## 3. Goals
- Reproducible benchmarking script (`backend/scripts/benchmark.py`) generating committed report tables (`reports/latency.md`).
- Explicit isolation between plain scoring latency, explain-path TreeSHAP latency, and end-to-end HTTP transport latency.
- Ordered optimization hierarchy with clear stopping conditions.

---

## 4. Non-goals
- Premature optimization before establishing hardware baselines.
- Multi-node distributed load testing.
- GPU acceleration (CPU inference comfortably satisfies single-digit ms requirements).

---

## 5. Architectural Design

### 5.1 Latency Boundary Definitions
- **In-Process Plain Latency:** High-resolution monotonic timer (`time.perf_counter()`) measuring feature alignment and LightGBM `booster.predict(df)`.
- **In-Process Explain Latency:** Plain scoring plus TreeSHAP `booster.predict(df, pred_contrib=True)` and top-$k$ attribution sorting.
- **End-to-End Latency:** Complete client HTTP request/response cycle over Uvicorn ASGI server.

### 5.2 Benchmark Harness (`backend/scripts/benchmark.py`)
1. **Warmup Phase:** 50 unrecorded transactions to prime CPU caches and JIT paths.
2. **Sequential Plain Inference:** 1,000 single-transaction scoring iterations.
3. **Sequential Explain Inference:** 1,000 single-transaction scoring + TreeSHAP iterations.
4. **End-to-End HTTP Load:** 1,000 requests sequential, followed by 8 concurrent async worker clients.
5. **System Context:** Captures CPU model, physical core count, RAM, OS, Python version, and LightGBM version.

---

## 6. Ordered Optimization Ladder

Optimizations are evaluated sequentially and halted as soon as p95 latency falls comfortably within budget ($< 25\text{ ms}$):

1. **Prediction Thread Concurrency:** Invoke `booster.predict(df, num_threads=1)` to avoid OpenMP thread creation and synchronization overhead on single-row matrices.
2. **Direct NumPy Feature Mapping:** Bypass Pandas single-row DataFrame construction by pre-allocating contiguous 1D NumPy arrays with integer category codes.
3. **Asynchronous SHAP Offloading:** For high-load environments, offload TreeSHAP computations for flagged transactions to a background worker pool while returning the immediate decision.
4. **Model Compilation:** Compile LightGBM booster using Treelite or ONNX Runtime (strictly guarded by the parity test suite).

---

## 7. Test Plan and Acceptance Criteria
1. `backend/scripts/benchmark.py` runs to completion and produces `reports/latency.md`.
2. Plain scoring p95 latency is documented under $50\text{ ms}$ on developer hardware.
3. Every optimization step verifies max absolute score difference $\le 10^{-6}$ against offline outputs.
4. Explain-path latency is reported explicitly and never blended into plain scoring figures.
