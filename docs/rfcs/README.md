# SENTRIX Request For Comments (RFC) Index

This directory hosts the technical architecture, design proposals, API contracts, and decision records for the SENTRIX Real-Time Fraud Detection Platform.

Every non-trivial feature begins with an RFC following the standard template below, adhering strictly to [`RULES.md`](../../RULES.md).

---

## 1. RFC Master Registry

| ID | Title | Status | Scope | Specification |
|---|---|---|---|---|
| **0001** | Scoring Service and API Contract | **Implemented** | Core FastAPI service, Pydantic schemas, LightGBM inference, parity validation | [`0001-scoring-service-and-api-contract.md`](0001-scoring-service-and-api-contract.md) |
| **0002** | Per-Transaction Explanations (TreeSHAP) | **Implemented** | Native TreeSHAP attribution, human-readable labels, conditional execution | [`0002-per-transaction-explanations.md`](0002-per-transaction-explanations.md) |
| **0003** | Prediction Logging and Stats Service | **Implemented** | SQLite WAL logging, async resilience, KPI aggregations, review feed | [`0003-prediction-logging-and-stats.md`](0003-prediction-logging-and-stats.md) |
| **0004** | Stream Simulator and Replay Engine | **Implemented** | Background test replay, pacing dial, loop control, synthetic drift injection | [`0004-stream-simulator.md`](0004-stream-simulator.md) |
| **0005** | Real-Time Drift and Quality Monitoring | **Implemented** | Population Stability Index (PSI), score drift, feature missingness shift | [`0005-drift-monitoring.md`](0005-drift-monitoring.md) |
| **0006** | Packaging, Containerization, and CI/CD | **Implemented** | Docker Compose, lightweight CI testing strategy, GitHub Actions | [`0006-packaging-testing-and-ci.md`](0006-packaging-testing-and-ci.md) |
| **0007** | SENTRIX React Analyst Dashboard | **Implemented** | Interactive Vite/React UI, live feed, review queue with SHAP, KPI metrics | [`0007-react-dashboard.md`](0007-react-dashboard.md) |
| **0008** | Latency Benchmarking and Serving Optimization | **Implemented** | Systematic benchmark harness, serving optimization ladder, latency reports | [`0008-latency-benchmarking-and-optimization.md`](0008-latency-benchmarking-and-optimization.md) |

---

## 2. RFC Lifecycle Stages

```
   ┌─────────┐      ┌──────────┐      ┌─────────────┐      ┌─────────────┐
   │  Draft  │ ───> │ Proposed │ ───> │ In Progress │ ───> │ Implemented │
   └─────────┘      └──────────┘      └─────────────┘      └─────────────┘
                          │
                          └───> ┌──────────┐
                                │ Rejected │
                                └──────────┘
```

1. **Draft:** Initial proposal being formulated.
2. **Proposed:** Ready for peer review and architectural validation.
3. **In Progress:** Accepted and actively being implemented in a dedicated branch (`rfc-NNNN-<name>`).
4. **Implemented:** Shipped to `main`, tests passing, documentation complete.
5. **Deferred / Rejected:** Closed without implementation with explicit rationale.

---

## 3. RFC Specification Template

When authoring a new RFC (`docs/rfcs/NNNN-feature-name.md`), use the following structure:

```markdown
# RFC NNNN: [Feature Title]

- **Status:** Proposed | In Progress | Implemented | Deferred
- **Author:** [Author Name]
- **Date:** YYYY-MM-DD
- **Related:** [RFC XXXX](XXXX-title.md)

---

## 1. Summary
A concise executive summary (1-2 paragraphs) explaining the capability and outcome.

## 2. Motivation
The business and technical rationale. What operational problem does this solve?

## 3. Goals & Non-goals
- **Goals:** Measurable, explicit deliverables.
- **Non-goals:** Explicit boundaries of what will NOT be addressed.

## 4. Architectural Design
- Component breakdown and module interactions.
- Data structures, state management, and file system impacts.

## 5. API / Interface Contracts
- Explicit endpoints, schemas, payloads, and response structures.
- Error codes and edge cases.

## 6. Alternatives Considered
Approaches evaluated and why they were rejected.

## 7. Risks and Mitigations
Identified performance, security, or stability risks and mitigation strategies.

## 8. Test Plan and Acceptance Criteria
Concrete verification checklist required before flipping status to "Implemented".
```
