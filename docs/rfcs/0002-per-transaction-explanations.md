# RFC 0002: Per-Transaction Explanations (TreeSHAP Reasons)

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-15
- **Related:** [RFC 0001: Scoring Service and API Contract](0001-scoring-service-and-api-contract.md), [RFC 0003: Prediction Logging and Stats](0003-prediction-logging-and-stats.md)

---

## 1. Summary
Provides real-time, per-transaction interpretability for flagged transactions (`review` or `block`) using LightGBM's native TreeSHAP implementation (`booster.predict(..., pred_contrib=True)`). Returns the top-$k$ risk-driving features with human-readable labels to empower fraud analysts reviewing the queue.

---

## 2. Motivation
In credit card fraud operations, a pure numeric risk score without justification is unactionable. Fraud analysts reviewing queued transactions require transparent, reliable signals explaining why a transaction scored high (e.g. anomalous card attribute, mismatch in email domain, extreme distance/frequency spike). Real-time TreeSHAP contributions provide mathematically consistent feature attributions directly from the trained tree ensemble.

---

## 3. Goals
- **Exact Additivity:** Explanations originate from the exact same tree ensemble that produced the score.
- **Top-$k$ Ranking:** Extract top-$k$ (default 5) features ranked by absolute log-odds contribution.
- **Human-Readable Labels:** Translate obscure IEEE-CIS column names (`card1`, `C13`, `id_31`) into domain-appropriate descriptions.
- **Selective Compute:** Restrict explanation compute to flagged transactions by default (`explain=auto`) to preserve sub-50 ms latency for the approved traffic bulk ($> 93\%$).

---

## 4. Non-goals
- Global model explanation dashboards (covered in offline research notebooks).
- Causal inference: SHAP values explain statistical model associations, not physical causes of fraud.
- Counterfactual recommendations (e.g., "what if amount was \$20?").
- Adding the external `shap` library at runtime (LightGBM built-in TreeSHAP is used directly).

---

## 5. Architectural Design

### 5.1 Algorithmic Method
Using LightGBM booster native prediction:
```python
contrib = booster.predict(frame, pred_contrib=True)
```
- Shape: `(1, n_features + 1)`.
- The first $n$ elements represent individual feature contributions in log-odds space ($\Delta \text{logit}$).
- The final element is the ensemble expected baseline log-odds $b_0$.
- **Mathematical Invariant:**
  $$\sigma\left(b_0 + \sum_{j=1}^M \phi_j\right) = \text{score} \pm 10^{-6}$$
  where $\sigma(z) = \frac{1}{1 + e^{-z}}$.

### 5.2 Feature Label Mapping & Anonymization
IEEE-CIS dataset contains both interpretable features and anonymized engineering groups. `backend/app/explain.py` manages a translation layer:
- **Known Semantic Columns:**
  - `TransactionAmt` $\to$ `"Transaction amount ($)"`
  - `ProductCD` $\to$ `"Product code"`
  - `P_emaildomain` / `R_emaildomain` $\to$ `"Purchaser / Recipient email domain"`
  - `addr1` / `addr2` $\to$ `"Billing postal code / Billing country code"`
  - `dist1` / `dist2` $\to$ `"Distance metric 1 / 2"`
  - `DeviceType` / `DeviceInfo` $\to$ `"Device type / Device hardware information"`
  - `id_30` / `id_31` $\to$ `"Operating system / Browser software"`
- **Patterned Features:**
  - `card1`--`card6` $\to$ `"Card attribute N"`
  - `C1`--`C14` $\to$ `"Counting feature N"`
  - `D1`--`D15` $\to$ `"Time-delta feature N"`
  - `M1`--`M9` $\to$ `"Match flag N"`
  - `V1`--`V339` $\to$ `"Engineered Vesta feature N"`
  - `id_01`--`id_38` $\to$ `"Identity attribute NN"`

Missing feature values are rendered explicitly as the string `"missing"` rather than omitted or represented as `NaN`, recognizing that missingness is a predictive signal.

---

## 6. Contract and Schema

### 6.1 Top-$k$ Reason Object
```json
{
  "feature": "card1",
  "label": "Card attribute 1",
  "value": "13926",
  "contribution": 0.8412,
  "direction": "raises_risk"
}
```
- `feature`: Raw dataset column name.
- `label`: Human-readable label.
- `value`: Raw value formatted as string, or `"missing"`.
- `contribution`: Float representing contribution in log-odds space.
- `direction`: `"raises_risk"` if $\phi_j > 0$, `"lowers_risk"` if $\phi_j < 0$.

### 6.2 Execution Rules
- `explain=auto` (default):
  - If `decision in ("review", "block")` $\to$ compute and return top-$k$ reasons.
  - If `decision == "approve"` $\to$ return `reasons: null` (skips TreeSHAP pass).
- `explain=true`: Always compute reasons regardless of decision.
- `explain=false`: Never compute reasons; return `null`.

---

## 7. Performance Considerations
- Benchmarking shows LightGBM TreeSHAP over 2,113 trees takes $\sim 20\text{--}35\text{ ms}$ for a single transaction.
- Because $\approx 94\%$ of transactions are approved, default `explain=auto` shields the dominant path from any TreeSHAP computation.
- Memory allocation is optimized by reusing the pre-constructed pandas DataFrame from the scoring pass.

---

## 8. Test Plan and Acceptance Criteria
1. **Mathematical Additivity:** For 200 sample transactions, $\sigma(\sum \text{contribs}) = \text{score}$ within $10^{-6}$.
2. **Execution Modes:**
   - `explain=false` produces `reasons: null` on all inputs.
   - `explain=auto` produces `reasons: null` on approved inputs and 5 reasons on flagged inputs.
   - `explain=true` produces 5 reasons on approved inputs.
3. **Ordering:** Reasons list is strictly ordered in descending order of $|\text{contribution}|$.
4. **Missing Values Handling:** Features where raw value was absent are clearly labeled `"missing"` without crashing.
5. **Latency Reporting:** Latency benchmarks verify explain-path latency is measured and isolated.
