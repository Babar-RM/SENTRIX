# RFC 0006: Packaging, Containerization, and CI/CD

- **Status:** Implemented
- **Author:** Babar
- **Date:** 2026-11-16
- **Related:** [RFC 0001](0001-scoring-service-and-api-contract.md) through [RFC 0005](0005-drift-monitoring.md), [RFC 0007](0007-react-dashboard.md)

---

## 1. Summary
Containerizes the SENTRIX backend service with Docker, establishes an automated CI pipeline with GitHub Actions, and implements a dual-tier testing strategy that executes reliably in clean repository clones without requiring binary model weights.

---

## 2. Motivation
To ensure production readiness and team reproducibility:
1. Anyone cloning the repository must be able to spin up the service via `docker compose up`.
2. CI must run on public runners where heavy binary model files (`lgbm_final.txt`) and proprietary Kaggle datasets cannot be checked into Git.
3. Code quality, type safety, and test assertions must gate every commit and pull request.

---

## 3. Goals
- Containerize backend via multi-stage Dockerfile (`python:3.11-slim`) with mounted artifact volumes.
- Automated GitHub Actions workflow testing linting, formatting, unit tests, and Docker builds.
- Model-agnostic CI testing using lightweight synthetic fixtures.

---

## 4. Non-goals
- Multi-cluster Kubernetes orchestrations or Helm charts.
- Public container registry publishing (local images only).
- Distributed end-to-end stress testing in CI runners.

---

## 5. Architectural Design

### 5.1 Dual-Tier Testing Strategy
To uphold SENTRIX Rule 4.1 (never commit raw datasets or binary models):
- **Fast / Mock CI Tests (Default):** `backend/tests/conftest.py` generates a lightweight synthetic LightGBM booster and feature specification in a temporary directory. Runs across all PRs in $< 10$ seconds without requiring real model weights.
- **Model Tests (`@pytest.mark.model`):** Local verification suite running against actual 2,113-tree weights and the 5,000-row test sample. Evaluates exact $\le 10^{-6}$ numerical parity and TreeSHAP additivity. Skipped automatically when weights are absent.

### 5.2 Container Topology
- **Base Image:** `python:3.11-slim` with system `libgomp1` (required by LightGBM OpenMP runtime).
- **Security:** Non-root execution (`useradd -m sentrix`).
- **Healthcheck:** Standard library Python probe hitting `http://localhost:8000/health`.
- **Volume Mounts:** Model weights and stream data are mounted at runtime, not baked into image layers:
  ```bash
  docker run -p 8000:8000 \
    -v ./backend/artifacts:/app/artifacts \
    -v ./backend/data:/app/data \
    -v sentrix-runtime:/app/runtime \
    sentrix-backend
  ```

---

## 6. GitHub Actions Workflow (`.github/workflows/ci.yml`)
- **Triggers:** Push to `main` and all pull requests.
- **Jobs:**
  1. `lint`: `ruff check .` and formatting inspection.
  2. `test`: `pytest -m "not model"` with code coverage reporting.
  3. `docker-build`: Validates Dockerfile buildability.

---

## 7. Test Plan and Acceptance Criteria
1. Clean clone executes `pytest -m "not model"` and passes with zero external downloads.
2. `docker compose up` starts the service, with `/health` returning HTTP 200.
3. Missing volume mounts cause the container to fail fast with informative logs.
4. Model-marked test suite passes locally when official model weights are present.
