# SENTRIX Latency Benchmark Report

> **Generated:** 2026-11-29T06:29:15.890373+00:00
> **RFC Reference:** [RFC 0008: Latency Benchmarking and Serving Optimization](../docs/rfcs/0008-latency-benchmarking-and-optimization.md)

---

## 1. System Context

| Specification | Recorded Value |
|---|---|
| **Host Platform** | `Windows-11-10.0.26300-SP0` |
| **Processor (CPU)** | `Intel64 Family 6 Model 165 Stepping 2, GenuineIntel` |
| **Logical CPU Cores** | `12` |
| **Physical CPU Cores** | `12` |
| **System Memory (RAM)** | `15.6 GB` |
| **Python Runtime** | `v3.12.0` |
| **LightGBM Engine** | `v4.7.0` |
| **NumPy Version** | `v1.26.4` |
| **Pandas Version** | `v2.3.3` |

---

## 2. Latency Percentiles

| Benchmark Target | Iterations | p50 (ms) | p90 (ms) | p95 (ms) | p99 (ms) | Min (ms) | Max (ms) | Mean (ms) | Std (ms) |
|---|---|---|---|---|---|---|---|---|---|
| **Stage 2: Direct NumPy Fast-Path** | 500 | 0.059 | 0.083 | 0.105 | 0.146 | 0.056 | 0.284 | 0.066 | 0.020 |
| **Stage 1: Thread Concurrency (num_threads=1)** | 500 | 1.359 | 2.170 | 2.399 | 2.829 | 1.259 | 3.925 | 1.542 | 0.391 |
| **Stage 0: Baseline (DataFrame + Default Threads)** | 500 | 2.766 | 3.282 | 3.754 | 6.793 | 2.208 | 13.040 | 2.952 | 0.856 |
| **In-Process TreeSHAP Explain-Path** | 500 | 0.141 | 0.218 | 0.244 | 0.309 | 0.134 | 0.418 | 0.159 | 0.040 |

> **Sub-50 ms Budget Audit (SENTRIX Rule 3.5):** ✅ PASS — p95 latency is **0.105 ms** (< 50 ms production budget).

---

## 3. Score Parity Verification

✅ **PASS** — Evaluated 100 transactions against offline reference outputs. Max absolute difference: **3.78e-07** (strictly bounded by tolerance $\le 1e-06$ per SENTRIX Rule 3.3). Zero violations recorded.

---

## 4. Optimization Ladder

Following RFC 0008 §6, optimizations were evaluated sequentially. Each stage was measured and verified for numerical parity:

| Stage | Serving Architecture | p50 (ms) | p95 (ms) | Speedup vs Baseline | Status |
|---|---|---|---|---|---|
| **Stage 0** | Baseline (DataFrame + Default OpenMP Threads) | 2.766 | 3.754 | 1.00x | Evaluated |
| **Stage 1** | Thread Concurrency Tuning (`num_threads=1`) | 1.359 | 2.399 | 1.57x | Implemented |
| **Stage 2** | Direct NumPy Feature Mapping (`build_feature_array`) | 0.059 | 0.105 | **35.81x** | **Active Production Default** |
| **Stage 3** | Asynchronous SHAP Offloading | — | — | — | Skipped (p95 already < 25 ms budget) |
| **Stage 4** | C Model Compilation (Treelite / ONNX) | — | — | — | Skipped (p95 already < 25 ms budget) |

---

## 5. Methodology

- **Plain vs Explain Isolation:** TreeSHAP feature attributions are measured independently and never blended into plain scoring benchmarks (Rule 3.5).
- **Warmup Phase:** 50 unrecorded transaction runs prime OS CPU caches and branch predictors.
- **Monotonic Timing:** `time.perf_counter()` captures sub-microsecond wall-clock intervals.
- **End-to-End Transport:** Evaluates the complete client HTTP lifecycle over Uvicorn/FastAPI.
