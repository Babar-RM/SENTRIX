# AGENTS.md: SENTRIX Real-Time Financial Fraud Detection

> **Notice:** Read this document first, then review [`RULES.md`](RULES.md). All architectural and implementation decisions live under [`docs/rfcs/`](docs/rfcs/README.md).

---

## 1. What This Project Is
**SENTRIX** is a production-grade, real-time card fraud scoring and decision platform built on the IEEE-CIS Fraud Detection dataset (Kaggle). 

The platform features:
- A high-performance **LightGBM** gradient boosted decision tree model evaluated on a strict chronological split.
- Dual decision thresholds mapping continuous risk scores into three operational tiers: **approve**, **review**, or **block**.
- Real-time **TreeSHAP** explanations returning top-$k$ risk drivers for flagged transactions.
- A **FastAPI** backend delivering sub-50 ms p95 single-transaction scoring latency.
- A **Stream Simulator** replaying held-out test transactions to simulate live payment network traffic.
- A **React Dashboard** offering live transaction feeds, KPI tracking, fraud analyst review queues, and drift monitoring.

---

## 2. Project Status

| Area / Component | Current State | Notes / Tracking |
|---|---|---|
| **Data Prep & EDA** | Completed | Merged transaction & identity data, memory optimization, exploratory analysis (`notebooks/00_setup.ipynb`) |
| **Chronological Split** | Completed | Strict 70/15/15 time split by `TransactionDT` (`notebooks/02_split.ipynb`) |
| **Baselines & Tuning** | Completed | Logistic Regression, Random Forest, LightGBM parameter tuning (`notebooks/03_baselines.ipynb`, `notebooks/04_lightgbm_tuning.ipynb`) |
| **Cost Optimization** | Completed | Operating threshold selection over financial utility matrices (`notebooks/05_threshold_cost.ipynb`) |
| **Final Train & Single Test** | Completed | Final 2,113-tree LightGBM model evaluated once on test set (`notebooks/06_final_train_test.ipynb`) |
| **Artifact Export** | Completed | Model weights, feature spec, threshold config, and 5,000-row stream sample (`notebooks/07_export_for_backend.ipynb`) |
| **Backend Core API & Parity** | Implemented | Production FastAPI scoring service, Pydantic contracts, sub-50 ms inference, parity script ([RFC 0001](docs/rfcs/0001-scoring-service-and-api-contract.md)) |
| **Backend Explainability** | Implemented | Production TreeSHAP log-odds feature attribution & human-readable labels ([RFC 0002](docs/rfcs/0002-per-transaction-explanations.md)) |
| **Backend Storage & Stats** | Implemented | Production SQLite WAL persistence, live KPI analytics, review feed ([RFC 0003](docs/rfcs/0003-prediction-logging-and-stats.md)) |
| **Stream Simulator** | Implemented | Background replay engine with pacing, looping, and drift injection ([RFC 0004](docs/rfcs/0004-stream-simulator.md)) |
| **Drift Monitoring** | Implemented | Real-time PSI, score distribution shift, missingness tracking ([RFC 0005](docs/rfcs/0005-drift-monitoring.md)) |
| **Packaging & CI** | Implemented | Docker Compose, lightweight CI testing fixtures, GitHub Actions ([RFC 0006](docs/rfcs/0006-packaging-testing-and-ci.md)) |
| **React Dashboard** | Implemented | Interactive Vite/React UI, live feed, review queue with SHAP, KPI metrics ([RFC 0007](docs/rfcs/0007-react-dashboard.md)) |
| **Latency Benchmarking** | Implemented | Serving optimization ladder and empirical benchmark report ([RFC 0008](docs/rfcs/0008-latency-benchmarking-and-optimization.md)) |

---

## 3. Environment & Storage Topology

| Environment / Host | Location | Responsibility / Stored Assets |
|---|---|---|
| **Google Colab** | Cloud GPU/CPU | Heavy data processing, LightGBM training, threshold tuning, notebook exports |
| **Google Drive** | `/content/drive/MyDrive/Financial-Fraud-Detection` | `dataset/raw/`, `dataset/processed/`, `models/`, intermediate experiment checkpoints |
| **GitHub Repository** | `SENTRIX` (this repo) | Codebase, notebooks, RFCs, documentation, benchmark report tables (`reports/`) |
| **GitHub Releases** | Release Assets | Binary model weights (`lgbm_final.txt`) (kept outside Git) |
| **Local Machine** | Developer workstation | FastAPI backend service, stream simulator, SQLite runtime database, React UI |

---

## 4. Repository Structure

```
SENTRIX/
├── AGENTS.md                            # Primary agent context and architectural roadmap
├── RULES.md                             # Non-negotiable repository and coding rules
├── .gitignore                           # Strict ignore rules for data, DBs, and binaries
├── docs/
│   └── rfcs/                            # Architecture RFCs and design proposals
│       ├── README.md                    # RFC Registry and standard authoring template
│       ├── 0001-scoring-service-and-api-contract.md
│       ├── 0002-per-transaction-explanations.md
│       ├── 0003-prediction-logging-and-stats.md
│       ├── 0004-stream-simulator.md
│       ├── 0005-drift-monitoring.md
│       ├── 0006-packaging-testing-and-ci.md
│       ├── 0007-react-dashboard.md
│       └── 0008-latency-benchmarking-and-optimization.md
├── notebooks/                           # Chronological Jupyter research notebooks
│   ├── 00_setup.ipynb                   # Raw data merge, memory downcasting, baseline EDA
│   ├── 02_split.ipynb                   # Chronological 70/15/15 time split & feature spec
│   ├── 03_baselines.ipynb               # Baseline models (Logistic Regression, Random Forest)
│   ├── 04_lightgbm_tuning.ipynb         # LightGBM parameter tuning & class imbalance checks
│   ├── 05_threshold_cost.ipynb          # Cost analysis curves & dual threshold optimization
│   ├── 06_final_train_test.ipynb        # Final model training and one-time test evaluation
│   └── 07_export_for_backend.ipynb      # Exporting model, feature spec, and stream sample
├── reports/                             # Small committed experimental benchmarks
│   ├── baselines.csv                    # Baseline model performance comparisons
│   ├── cost_analysis.csv                # Financial cost matrices across threshold grids
│   ├── cost_analysis_fine.csv           # Fine-grained threshold cost calculations
│   ├── cost_curve.png                   # Financial cost vs threshold visualization curve
│   ├── cost_summary.json                # Summary of cost reductions at $5, $10, $25 review cost
│   ├── feature_importance.csv           # Global LightGBM gain feature importances (432 features)
│   ├── lgbm_configs.csv                 # Hyperparameter configuration search comparisons
│   ├── lgbm_spw_on_best.csv             # Scale_pos_weight sensitivity test results
│   └── test_results.json                # Final offline test evaluation metrics
├── backend/                             # FastAPI scoring backend
│   ├── requirements.txt                 # Backend Python package dependencies
│   ├── artifacts/                       # Model metadata and configuration
│   │   ├── README.md                    # Artifact download and management instructions
│   │   ├── feature_spec.json            # Authoritative feature ordering and category mappings
│   │   ├── threshold.json               # Dual threshold values (review: 0.02, block: 0.4116)
│   │   ├── model_card.json              # Documented model provenance and test metrics
│   │   └── lgbm_final.txt               # [Git-ignored] Trained LightGBM booster weights
│   ├── app/                             # Application source code
│   │   ├── config.py                    # Environment and path configurations
│   │   ├── schemas.py                   # Pydantic request/response data models
│   │   ├── scoring.py                   # FraudScorer inference and parity engine
│   │   ├── explain.py                   # TreeSHAP feature attribution module
│   │   ├── storage.py                   # SQLite WAL persistence layer
│   │   ├── stats.py                     # Aggregation, KPIs, and percentile calculations
│   │   └── main.py                      # FastAPI application and route definitions
│   ├── data/                            # [Git-ignored] Stream data storage
│   │   └── stream_sample.parquet        # 5,000-row held-out sample for parity and replay
│   ├── runtime/                         # [Git-ignored] Runtime databases and logs
│   │   └── predictions.db               # SQLite transactional prediction database
│   ├── scripts/                         # Verification and administrative scripts
│   │   └── check_parity.py              # Golden parity script (notebook vs backend)
│   └── tests/                           # Automated test suite (unit and integration tests)
└── frontend/                            # React / Vite dashboard (planned)
```

---

## 5. Dataset Specifications & Invariants
- **Data Source:** IEEE-CIS Fraud Detection dataset. `train_transaction.csv` ($590,540 \times 394$) left-joined with `train_identity.csv` ($144,233 \times 41$) on `TransactionID` $\to 590,540 \times 434$.
- **Class Imbalance:** Baseline fraud prevalence is **3.5%**. `ProductCD = 'C'` displays the highest fraud incidence (11.7%); `ProductCD = 'W'` accounts for the highest fraud volume due to aggregate transaction density.
- **Handling Missingness:** 12 columns exhibit $> 90\%$ missing values. These columns are deliberately retained: missingness in card transactions represents strong fraud/device signal, natively handled by LightGBM split finders without imputation.
- **Input Feature Space:** **432 features** (401 numeric features, 31 categorical features) after excluding `isFraud` (target) and `TransactionID` (identifier).
- **Chronological Split:** Strictly ordered by `TransactionDT` into 70/15/15 partitions:
  - **Train:** 413,378 records (fraud rate: 3.52%)
  - **Validation:** 88,581 records (fraud rate: 3.43%)
  - **Test:** 88,581 records (fraud rate: 3.48%)

---

## 6. Trained Model Details
- **Architecture:** LightGBM Classifier (`Config_2`), comprising **2,113 decision trees** without artificial class weights (`scale_pos_weight = 1`).
- **Hyperparameters:** `num_leaves: 64`, `learning_rate: 0.05`, `colsample_bytree: 0.5`, `min_child_samples: 50`, `reg_lambda: 1.0`, `subsample: 0.8` (`subsample_freq: 1`), `random_state: 42`.
- **Early Stopping:** Evaluated on validation PR-AUC with a 100-round patience window.
- **Empirical Model Benchmarks:**
  - Logistic Regression baseline: Val PR-AUC **0.383**
  - Random Forest baseline: Val PR-AUC **0.522**
  - Default LightGBM: Val PR-AUC **0.615**
  - Tuned LightGBM (`Config_2`): Val PR-AUC **0.638**
  - Imbalance weighting tests (`scale_pos_weight` 3 / 5 / 10): Val PR-AUC **0.618 / 0.623 / 0.604** (confirming weighting damaged PR-AUC).
- **Integrity Note:** Techniques not run (e.g., SMOTE, focal loss, Isolation Forests, Optuna) must **never** be claimed.

---

## 7. Validated Test Results (Evaluated Once)
- **Primary Metrics:** Test **PR-AUC: 0.555**, Test **ROC-AUC: 0.903** (Validation PR-AUC was 0.638).
- **Dual Decision Thresholds (Selected on Validation Set):**
  - **Review Threshold:** $\ge \mathbf{0.0200}$
  - **Block Threshold:** $\ge \mathbf{0.4116}$
- **Operational Performance on Test Split:**
  - **Flagged Tier (Review + Block):** Flags **6.4%** of total transaction volume. Achieves **0.35 precision** and **0.64 recall**.
  - **Block Tier (Direct Decline):** Achieves **0.84 precision** and **0.32 recall** (capturing high-confidence fraud).
- **Projected Financial Savings vs. Baseline (No Model):**
  - At \$5 manual review cost: **58.1% to 58.6% cost reduction**
  - At \$10 manual review cost: **52.1% to 54.6% cost reduction**
  - At \$25 manual review cost: **34.1% to 42.8% cost reduction**
  *(Assumes missed fraud expense = \$100 fixed or actual `TransactionAmt`; false alarm expense = review cost).*
- **Score Semantics:** Model scores are monotonic **risk scores**, not calibrated empirical probabilities (understating real probability by $4\times\text{--}8\times$).

---

## 8. Online Scoring Architecture

```
Incoming Request (POST /predict)
               │
               ▼
   Pydantic Schema Validation (schemas.py)
   - Ensure TransactionAmt > 0
   - Extract raw features
               │
               ▼
   Feature Construction & Alignment (scoring.py)
   - Align against feature_spec.json (432 columns)
   - Encode unseen categories safely as NaN
               │
               ▼
   LightGBM Inference (scoring.py)
   - In-memory Booster prediction
   - Latency timer (sub-50 ms budget)
               │
               ▼
   Decision Thresholding (threshold.json)
   - score >= 0.4116 -> 'block'
   - score >= 0.0200 -> 'review'
   - score <  0.0200 -> 'approve'
               │
               ▼
   Conditional Explainability (explain.py)
   - If decision != 'approve' and explain != 'false':
     Execute LightGBM TreeSHAP (pred_contrib=True)
     Extract top-k log-odds features with readable labels
               │
               ▼
   Resilient Persistence (storage.py)
   - Best-effort write to SQLite WAL (predictions.db)
   - Logging failure never disrupts scoring
               │
               ▼
   Client Response (HTTP 200)
```

---

## 9. API Overview
For detailed endpoint schemas, refer to the corresponding RFCs:
- **`POST /predict`** ([RFC 0001](docs/rfcs/0001-scoring-service-and-api-contract.md)): Evaluates transaction risk score, decision, latency, and reasons.
- **`GET /health`** ([RFC 0001](docs/rfcs/0001-scoring-service-and-api-contract.md)): System health check, readiness probe, and artifact verification.
- **`GET /model-info`** ([RFC 0001](docs/rfcs/0001-scoring-service-and-api-contract.md)): Active model version, checksum, thresholds, and performance metrics.
- **`GET /stats`** ([RFC 0003](docs/rfcs/0003-prediction-logging-and-stats.md)): Live aggregation KPIs, volume by tier, amounts, latency percentiles, and score distributions.
- **`GET /predictions/recent`** ([RFC 0003](docs/rfcs/0003-prediction-logging-and-stats.md)): Paginated recent transaction feed for analyst review.
- **`POST /admin/reset`** ([RFC 0003](docs/rfcs/0003-prediction-logging-and-stats.md)): Development database truncate endpoint (protected by `ALLOW_ADMIN_RESET=1`).

---

## 10. Developer Commands

All backend commands are executed from the `backend/` directory:

```bash
# 1. Initialize and activate virtual environment
python -m venv .venv

# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# 2. Install backend dependencies
pip install -r requirements.txt

# 3. Verify inference parity against notebook sample
python scripts/check_parity.py

# 4. Run automated test suite
pytest

# 5. Launch local development server
uvicorn app.main:app --reload --port 8000
```

---

## 11. Definition of Done for Any Change
1. **RFC Alignment:** An approved RFC exists in `docs/rfcs/`, with contracts and schemas kept strictly up to date.
2. **Automated Testing & Parity:** All unit and integration tests pass, with the parity check strictly confirming max absolute difference $\le 10^{-6}$ against offline outputs.
3. **Hygiene Assurance:** No data parquet files, SQLite databases, binary model weights, or secrets are staged in git (`git status` verified).
4. **Documentation:** Documentation, schemas, and README updated to reflect any modified behavior.
