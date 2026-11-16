# RULES.md

Non-negotiable rules for anyone (human or AI agent) working in this repository.
If a rule seems wrong for a task, stop and state your reasoning explicitly. Do not work around it.

See also: [`AGENTS.md`](AGENTS.md) for project context and [`docs/rfcs/README.md`](docs/rfcs/README.md) for feature design.

---

## 1. Data and Leakage
1. **Chronological Splitting Only:** Never split data randomly. All splits are strictly chronological by `TransactionDT`.
2. **Fit on Train Only:** Never fit encoders, imputers, scalers, or thresholds on validation or test splits.
3. **One-Time Test Set Usage:** The test set is evaluated **exactly once** (at the conclusion of `notebooks/06_final_train_test.ipynb`). Never tune hyperparameters, features, or thresholds after inspecting test evaluation results.
4. **Identifier Isolation:** `TransactionID` is strictly an identifier and must never be used as a model feature.
5. **Preserve Missingness:** Do not drop high-missingness columns or impute missing values with zero by default. Missingness is an informative fraud signal, and LightGBM handles missing values natively.
6. **Feature Consistency:** Feature engineering and encoding logic must reside in one authoritative place (`backend/artifacts/feature_spec.json` and `backend/app/scoring.py`), exactly mirroring offline training. Any modification requires passing the parity check (`backend/scripts/check_parity.py`).

---

## 2. Modeling and Reporting Honesty
1. **Primary Metric:** The primary optimization and evaluation metric is **PR-AUC**. Never headline raw accuracy on imbalanced fraud datasets.
2. **Honest Reporting:** Always report **test set** metrics in the README, model cards, and external documentation. Validation metrics are optimistic (used solely for early stopping and threshold selection).
3. **Explicit Cost Assumptions:** Financial savings estimates are projections based on explicit assumptions. Always document assumed costs alongside figures (e.g., review cost per transaction, missed fraud cost).
4. **Risk Score Semantics:** The model output is a continuous monotonic **risk score**, not an empirical probability. Validation demonstrates uncalibrated scores understate actual fraud rates. Never label or display output as a calibrated probability in the API, UI, or documentation.
5. **SHAP Interpretation Limits:** SHAP attributions and feature importance describe internal model associations, not root causes of fraud. UI copy and analytical reports must state this distinction explicitly.
6. **Technique Integrity:** Never claim techniques (e.g. SMOTE, focal loss, Isolation Forests, Optuna) unless they have been genuinely implemented, executed, and evaluated in the repository.
7. **Transparent Results:** If an experimental evaluation yields disappointing or negative results, document and report it transparently.

---

## 3. Serving and Production Backend
1. **Single Startup Load:** Load the model booster once during application startup. Fail fast immediately if any required artifact is missing or corrupted.
2. **Externalized Thresholds:** Decision thresholds must be loaded dynamically from `backend/artifacts/threshold.json`, never hardcoded in application logic.
3. **Parity Threshold:** Online scoring outputs must match offline notebook scores within an absolute difference of $\le 10^{-6}$ (`backend/scripts/check_parity.py`).
4. **Logging Fault Isolation:** Prediction persistence and logging are best-effort. A logging or database failure must never fail or add latency to a scoring response.
5. **Latency Budget:** Single-transaction scoring must achieve p95 latency under $50\text{ ms}$ (unexplained path). Measure before optimizing, and benchmark the TreeSHAP explain path independently.
6. **Information Shielding:** Never expose server stack traces to clients. Log exceptions server-side with structured error contexts and return safe generic error payloads.
7. **Robust Input Handling:** Unseen categorical levels, missing fields, or unknown extra payload keys must never crash the service.

---

## 4. Git and Repository Hygiene
1. **Data and Artifact Protection:** Never commit:
   - Raw or processed dataset files (`*.parquet`, `*.csv` in dataset directories).
   - Trained binary model weights (`backend/artifacts/lgbm_final.txt`).
   - SQLite runtime database files (`*.db`, `*.sqlite`).
   - Environment files (`.env`).
   - Kaggle competition derived rows (redistribution prohibited).
   *Exception:* Curated small benchmark tables in `reports/*.csv` and `reports/*.json` are committed.
2. **Pre-commit Inspection:** Always run and review `git status` before executing commits.
3. **RFC-First Workflow:** Every non-trivial feature requires an approved RFC (`docs/rfcs/NNNN-title.md`) before implementation, a dedicated branch `rfc-NNNN-<name>`, and a PR flipping the RFC status to `Implemented`.
4. **Conventional Commits:** Adhere strictly to conventional commit syntax:
   `feat(...)`, `fix(...)`, `docs(...)`, `test(...)`, `chore(...)`, `refactor(...)`.
5. **Zero Secrets:** Never commit API keys, cloud credentials, tokens, or personal identity data.

---

## 5. Code Standards
1. **Modern Python:** Python 3.10+, strict type annotations on public functions, and modular, single-purpose components.
2. **Test Coverage:** Every behavior specified in an RFC test plan must have corresponding automated unit/integration tests in `backend/tests/`.
3. **Dependency Discipline:** No new external dependency may be added without an explicit one-line justification in the pull request.
4. **Runtime SHAP Discipline:** Never import or package the external `shap` library in the runtime backend; utilize LightGBM's native C++ `predict(..., pred_contrib=True)`.
5. **Notebook Hygiene:** Notebooks must start with Drive mount and path initialization cells, persist intermediate stages to Drive, and avoid persisting raw data row outputs in cell metadata.

---

## 6. Working Style and Assistance
1. **Actionable Delivery:** Provide clear, file-by-file guidance with complete, runnable code files rather than partial snippets.
2. **No Bundled Code Packages:** Avoid delivering code as opaque zip archives.
3. **Explicit Assumptions:** Clearly document assumptions. Inquire for clarification only when genuinely blocked on a design decision.
4. **Scope Isolation:** Do not perform unrelated refactoring across unaffected modules while implementing a specific RFC.
