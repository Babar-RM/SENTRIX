# RFC 0007: SENTRIX React Analyst Dashboard

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-16
- **Related:** [RFC 0001](0001-scoring-service-and-api-contract.md) through [RFC 0006](0006-packaging-testing-and-ci.md)

---

## 1. Summary
A modern, responsive single-page React dashboard built with Vite, TypeScript, and Tailwind CSS. Provides real-time transaction monitoring, interactive KPI cards, analyst review queues with TreeSHAP explanations, score distribution graphs, and stream simulator controls.

---

## 2. Motivation
Production fraud detection platforms require an operational interface for fraud risk analysts. The dashboard renders real-time scoring tangible: allowing operators to triage review queues, inspect model explanations, control traffic replay, and observe live drift metrics.

---

## 3. Goals
- **Real-Time Visibility:** Live streaming feed of authorization decisions with status polling.
- **Analyst Triage Queue:** Filterable review queue with slide-over drawers detailing top-$k$ TreeSHAP drivers.
- **Simulator & Drift Controls:** Dial transactions-per-second, toggle looping, and inject synthetic drift from the UI.
- **Strict Copy Compliance:** Adherence to SENTRIX Rule 2.4 & Rule 2.5 (label outputs as "Risk score", never "probability"; reasons labeled "Model drivers, not proof of fraud").

---

## 4. Non-goals
- Analyst user authentication, session RBAC, or SSO.
- Real-time WebSockets or server-sent events (efficient TanStack Query polling suffices).
- In-dashboard transaction authoring form.

---

## 5. Architectural Design

### 5.1 Tech Stack
- **Framework:** React 18 with TypeScript and Vite.
- **Styling:** Tailwind CSS with Lucide icons.
- **Data Fetching:** TanStack Query (React Query) with configurable polling intervals.
- **Visualizations:** Recharts for score histograms and latency curves.

### 5.2 Dashboard Panels & Polling Intervals
| Panel Component | Endpoint | Polling Frequency | Operational Purpose |
|---|---|---|---|
| **Control Bar** | `/simulator/*` | 2 s | Start, stop, speed dial, drift perturbation |
| **KPI Cards** | `/stats` | 2 s | Total throughput, tier rates, p95 latency, reviewed value |
| **Live Stream Feed** | `/predictions/recent?since_id=` | 1 s | Reverse chronological authorization log |
| **Review Queue** | `/predictions/recent?decision=review` | 2 s | Prioritized queue of flagged transactions |
| **Score Distribution** | `/stats` | 2 s | Risk score histogram overlaid with dual decision thresholds |
| **Drift Monitor** | `/drift` | 10 s | PSI status badge, flag-rate shifts, top drifted features |
| **Model Provenance** | `/model-info` | On load | Model version hash, 432 feature count, test PR-AUC |

---

## 6. Frontend Contract & UI Copy Standards
- **Risk Score Semantics:** Always displayed as **"Risk Score"** $[0, 1]$, never as a probability percentage.
- **SHAP Caveats:** Top-$k$ explanations are headed: *"Key model drivers (statistical associations, not legal proof of fraud)"*.
- **Simulation Transparency:** When the simulator is active, a prominent banner reads: *"Simulation: replayed held-out test transactions"*. When `amount_multiplier != 1.0`, an alert reads: *"Synthetic drift active"*.
- **Accessibility:** Operational tiers use distinct iconography and text labels in addition to color (Green: Approve, Amber: Review, Red: Block).

---

## 7. Test Plan and Acceptance Criteria
1. **Component Testing:** Vitest and React Testing Library tests covering loading, empty, populated, and API error states.
2. **Build Verification:** `npm run build` generates optimized production assets without TypeScript errors.
3. **End-to-End Workflow:** Starting simulator updates live feed, increments KPIs, populates review queue with TreeSHAP reasons, and displays drift alerts upon perturbation.
4. **Copy Audit:** Automated grep verifying zero occurrences of "probability" in user-facing copy.
