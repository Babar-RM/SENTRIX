# RFC 0005: Real-Time Drift and Data Quality Monitoring

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-16
- **Related:** [RFC 0003: Prediction Logging and Stats](0003-prediction-logging-and-stats.md), [RFC 0004: Stream Simulator](0004-stream-simulator.md), [RFC 0007: React Dashboard](0007-react-dashboard.md)

---

## 1. Summary
Monitors operational score distribution shifts and key feature distribution drift against offline training reference distributions using the Population Stability Index (PSI). Exposes real-time drift assessments and status alerts via `GET /drift`.

---

## 2. Motivation
In credit card fraud operations, adversarial fraud techniques and payment channel behaviors shift continuously. In offline benchmarks, SENTRIX saw validation PR-AUC of **0.638** drop to **0.555** on the held-out test split, and block-tier precision fell from $0.90$ to $0.84$. Production fraud systems cannot afford to wait for delayed chargeback labels (which take 30–90 days to settle); they require immediate, unsupervised statistical drift signals.

---

## 3. Goals
- **Composite Drift Assessment:** Compute and categorize overall platform health into `ok`, `warning`, or `alert` tiers.
- **Per-Feature Granularity:** Monitor top high-gain predictive features alongside overall risk score distributions.
- **Decoupled Reference Baselines:** Baseline statistics generated offline and loaded at service startup (`reference_stats.json`).
- **Interactive Drift Trigger:** Detects synthetic drift injected by the stream simulator (`amount_multiplier != 1.0`).

---

## 4. Non-goals
- Automated continuous retraining or automated threshold adjustment.
- Heavy statistical monitoring frameworks (e.g. Evidently AI, NannyML) in the real-time scoring path.
- Kolmogorov-Smirnov test sample caching (PSI uses pre-binned proportions).

---

## 5. Architectural Design

### 5.1 Baseline Reference Statistics (Offline Export)
Exported from Colab notebook `08_reference_stats.ipynb` into `backend/artifacts/`:
- `monitored_features.json`: Top 20 features by LightGBM gain from `reports/feature_importance.csv`, guaranteeing inclusion of `TransactionAmt` and `ProductCD`.
- `reference_stats.json`:
  - **Numeric Features:** 10 quantile bins derived from training deciles, plus a dedicated `missing` bucket.
  - **Categorical Features:** Top 10 category proportions from training, plus `other` and `missing`.
  - **Score Baseline:** 9 fixed bins derived from validation set predictions (avoids training overfit bias).
  - **Baseline Flag Rate:** Validation set review+block proportion ($0.0582$).

### 5.2 Real-Time Drift Computation
When scoring, the unified pipeline extracts values of the 20 monitored features into `predictions.monitor_json`.
`GET /drift` reads the latest evaluation window (default: 1,000 predictions) and calculates PSI:
$$\text{PSI} = \sum_{i=1}^B \left(a_i - e_i\right) \times \ln\left(\frac{a_i}{e_i}\right)$$
where $a_i$ is actual live proportion, $e_i$ is reference proportion, with frequency floored at $10^{-4}$ to avoid division by zero.

### 5.3 Health Tier Heuristics
| Population Stability Index (PSI) | Operational Tier | Action Required |
|---|---|---|
| $\text{PSI} < 0.10$ | `ok` | Stable; no meaningful distribution shift |
| $0.10 \le \text{PSI} \le 0.25$ | `warning` | Moderate shift; monitor analyst review rates |
| $\text{PSI} > 0.25$ | `alert` | Significant drift; investigate channel / feature shift |

**Composite Rules:**
- `alert`: Score $\text{PSI} > 0.25$ OR $\ge 3$ features in `alert`.
- `warning`: Score $\text{PSI} > 0.10$ OR any single feature in `alert` OR $\ge 3$ features in `warning`.
- `insufficient_data`: Sample size $< 300$ predictions in evaluation window.
- `ok`: Default state when thresholds are satisfied.

---

## 6. API Specification

### `GET /drift`
#### Query Parameters
- `window` (int, default: 1000, min: 100, max: 5000): Evaluation window size.
- `source` (optional string): Filter by `api` or `simulator`.

#### Response Payload
```json
{
  "status": "warning",
  "window_size": 1000,
  "score_psi": 0.14,
  "flag_rate": {
    "current": 0.071,
    "reference": 0.0582
  },
  "features": [
    { "name": "TransactionAmt", "psi": 0.31, "level": "alert" },
    { "name": "card1", "psi": 0.04, "level": "ok" }
  ],
  "reference": { "features": "train", "scores": "validation" },
  "generated_at": "2026-11-16T10:20:00Z"
}
```
Results are cached in-memory for 10 seconds to protect against high polling frequency.

---

## 7. Test Plan and Acceptance Criteria
1. **Mathematical Accuracy:** PSI calculation exactly matches a hand-calculated reference vector.
2. **Identity Stability:** Identical distributions yield $\text{PSI} \approx 0.00$.
3. **Drift Detection:** Perturbed stream with `amount_multiplier = 3.0` triggers `alert` level on `TransactionAmt`.
4. **Data Threshold Guard:** Windows with $< 300$ rows return status `insufficient_data`.
5. **Categorical Binning:** Unseen categories fall into `other`; nulls fall into `missing`.
6. **Graceful Degradation:** Missing reference files return HTTP 503 `monitoring_not_configured` without degrading the `/predict` endpoint.
