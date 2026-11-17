# Real-Time Financial Fraud Detection

Score card transactions as **approve**, **review** or **block** using a single LightGBM model, thresholds chosen from a dollar-cost analysis, and (planned) per-transaction explanations. Built on the IEEE-CIS Fraud Detection dataset (Kaggle) with a strict time-based evaluation.

The project has three parts: an offline modeling pipeline (done), a FastAPI scoring backend with a stream simulator and drift monitoring (in progress), and a React dashboard (planned).

> **Honest summary:** on a chronological hold-out the model reaches **PR-AUC 0.555** and **ROC-AUC 0.903**. At the chosen operating point it flags about 6.4% of transactions and catches about 64% of fraud, for an estimated 52% to 58% lower fraud cost than having no model (at a $5 to $10 review cost). These dollar figures rest on stated assumptions, see [Results](#results).

---

## Table of contents

- [Highlights](#highlights)
- [Project status](#project-status)
- [Results](#results)
- [Dataset](#dataset)
- [Approach](#approach)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Getting started](#getting-started)
- [API (planned contract)](#api-planned-contract)
- [Design documents (RFCs)](#design-documents-rfcs)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [Working on this repo](#working-on-this-repo)
- [Data terms and license](#data-terms-and-license)
- [Acknowledgments](#acknowledgments)

---

## Highlights

- **Time-aware evaluation.** A chronological 70/15/15 split on `TransactionDT`. Random splits would leak future fraud patterns into training.
- **Imbalance handled where it matters.** About 3.5% of transactions are fraud. Models are selected on **PR-AUC**, not accuracy. Class weights were tested and did not help the final model.
- **Cost-based decisions.** Thresholds come from a cost analysis (missed fraud vs false alarm), not the default 0.5. Two thresholds give three outcomes: approve, review, block.
- **Test set used once.** Validation drove all choices. The test number is reported as measured, including the drop from validation.
- **Design-first backend.** Every backend feature has an RFC in [`docs/rfcs/`](docs/rfcs/).
- **Reproducible.** Notebooks run end to end in Google Colab. Large files stay out of git.

## Project status

| Area | State |
|---|---|
| Data merge, EDA, chronological split | Done |
| Baselines, LightGBM tuning, cost/threshold analysis | Done |
| Final model trained and evaluated once on test | Done |
| Artifact export and replay sample | Done (notebook 07) |
| Scoring module with parity check against the notebook | Written (`backend/app/scoring.py`, `backend/scripts/check_parity.py`) |
| API: `/predict`, `/health`, `/model-info` | Designed (RFC 0001), implementation next |
| Per-transaction explanations | Designed (RFC 0002) |
| Prediction log and `/stats` | Designed (RFC 0003) |
| Stream simulator | Designed (RFC 0004) |
| Drift monitoring | Designed (RFC 0005) |
| Docker, tests, CI | Designed (RFC 0006) |
| React dashboard | Designed (RFC 0007) |
| Latency benchmark | Designed (RFC 0008). **Not yet measured**; target p95 < 50 ms |

---

## Results

All numbers below are on the **untouched test set** (the most recent 15% of transactions, 88,581 rows) unless marked as validation.

### Model quality

| Metric | Value | Note |
|---|---|---|
| PR-AUC | **0.555** | No-skill baseline is the fraud rate, about 0.035 |
| ROC-AUC | **0.903** | Optimistic under heavy imbalance, so PR-AUC is the headline |

### Decision tiers

Thresholds were chosen on validation data and then fixed.

| Tier | Rule (risk score) | Share of test traffic |
|---|---|---|
| Approve | below 0.02 | 93.6% |
| Review | 0.02 to below 0.4116 | 5.1% |
| Block | 0.4116 or above | 1.3% |

| Operating point | Precision | Recall |
|---|---|---|
| Review + block (everything flagged) | 0.348 | 0.641 |
| Block only | 0.835 | 0.322 |

### Validation vs test

| Metric | Validation | Test |
|---|---|---|
| PR-AUC | 0.638 | 0.555 |
| ROC-AUC | 0.927 | 0.903 |
| Flagged share | 5.8% | 6.4% |
| Flag precision / recall | 0.405 / 0.687 | 0.348 / 0.641 |
| Block precision / recall | 0.900 / 0.380 | 0.835 / 0.322 |

Validation was used to pick the number of trees and the thresholds, so it is optimistic. The test period is also the newest data, so drift contributes. This setup cannot separate the two effects.

### Estimated cost reduction vs no model (test)

Assumptions: a missed fraud costs either a flat $100 or the real `TransactionAmt`; a false alarm costs the review cost shown; correctly flagged fraud has no extra cost. These are assumptions, not measured business costs.

| Review cost per false alarm | Saved (flat $100 per miss) | Saved (real amount per miss) |
|---|---|---|
| $5 | 58.1% | 58.6% |
| $10 | 52.1% | 54.6% |
| $25 | 34.1% | 42.8% |

The review threshold (0.02) suits roughly a $10 to $15 review cost. If review is more expensive, a higher threshold is better. Thresholds live in a config file and can change without retraining.

### How the best threshold depends on review cost (validation sweep)

| Review cost | Best threshold | Flagged | Precision | Recall | Saved |
|---|---|---|---|---|---|
| $5 | 0.0075 | 11.3% | 0.24 | 0.80 | 67% |
| $10 | 0.015 | 7.0% | 0.35 | 0.72 | 59% |
| $25 | 0.04 | 3.9% | 0.55 | 0.62 | 50% |
| $50 | 0.095 | 2.6% | 0.71 | 0.53 | 42% |

---

## Dataset

[IEEE-CIS Fraud Detection](https://www.kaggle.com/c/ieee-fraud-detection) (Kaggle, data from Vesta Corporation).

| Item | Value |
|---|---|
| Transactions (`train_transaction.csv`) | 590,540 rows, 394 columns |
| Identity records (`train_identity.csv`) | 144,233 rows, 41 columns |
| After left join on `TransactionID` | 590,540 rows, 434 columns |
| Fraud rate | 3.5% |
| Model input | 432 features (after dropping `isFraud` and `TransactionID`) |
| Split (chronological) | train 413,378, validation 88,581, test 88,581 |

Notes from the EDA:

- Product code **C** has the highest fraud rate (11.7%). Product code **W** has the most fraud cases simply because it has the most transactions.
- 12 columns are more than 90% missing. They are **kept**: missingness itself carries signal, and LightGBM handles missing values natively.
- Many features are anonymized (`V1` to `V339`, `C*`, `D*`, `M*`, `card*`, `id_*`), so feature importance cannot be read as business meaning.

**The dataset is not included in this repository.** See [Data terms and license](#data-terms-and-license).

---

## Approach

### Pipeline

```
raw CSVs -> merge -> chronological split -> baselines -> LightGBM tuning
         -> cost/threshold analysis -> final train + single test evaluation
         -> export artifacts for serving
```

### Model selection (validation set)

| Model | PR-AUC | ROC-AUC |
|---|---|---|
| Logistic regression (balanced weights, numeric features only) | 0.383 | 0.837 |
| Random forest | 0.522 | 0.903 |
| LightGBM, plain | 0.615 | 0.921 |
| LightGBM, `scale_pos_weight` 3 / 5 / 10 | 0.618 / 0.623 / 0.604 | 0.919 / 0.920 / 0.917 |
| **LightGBM Config_2 (final)** | **0.638** | **0.927** |
| Config_2 with `scale_pos_weight` 3 / 5 | 0.637 / 0.627 | 0.927 / 0.924 |

The final model is **one LightGBM ensemble of 2,113 trees**, no class weights. Key parameters: `num_leaves=64`, `learning_rate=0.05`, `colsample_bytree=0.5`, `min_child_samples=50`, `reg_lambda=1`, `subsample=0.8`, seed 42, early stopping on validation PR-AUC. Class weights did not improve ranking quality, so they were left out, which also keeps scores closer to probabilities.

### Handling class imbalance

1. Evaluate with PR-AUC and precision/recall, never accuracy. A model that approves everything is 96.5% "accurate" and catches no fraud.
2. Test class weights (`scale_pos_weight`). No gain on the tuned model.
3. Move the decision threshold using a cost analysis instead of using 0.5.
4. Keep missing values as a signal.
5. Split by time to avoid leakage.

Not used in this project: SMOTE, focal loss, Isolation Forest, hyperparameter search with Optuna.

### From score to decision

The model outputs a **risk score** from 0 to 1. This is **not a calibrated probability**: on validation, scores understated the true fraud rate by roughly 4 to 8 times. Decisions are unaffected, because thresholds were chosen empirically, but the score should never be shown as a probability.

| Score | Decision |
|---|---|
| below review threshold (0.02) | approve |
| from review threshold up to block threshold (0.4116) | review |
| at or above block threshold | block |

The block threshold is the lowest score reaching 90% precision on validation.

---

## Architecture

```
OFFLINE (Google Colab + Google Drive)
  Kaggle CSVs -> notebooks 01-07 -> model + feature spec + thresholds
                                          |
                                          v  (artifacts, loaded once)
ONLINE (local, FastAPI)
  request -> validate -> build features (same spec as training)
          -> LightGBM score -> decision from thresholds
          -> [if flagged] TreeSHAP top reasons
          -> log to SQLite -> response
                     ^                    |
   stream simulator -+                    v
   (replays held-out data)       /stats  /drift  /predictions/recent
                                          |
                                          v
                                  React dashboard
```

Feature handling is defined once (`feature_spec.json` plus `scoring.py`) and verified against the notebook with a parity check, because mismatched training and serving features are a common silent failure.

---

## Repository layout

```
fraud-detection-system/
├── README.md
├── AGENTS.md                   # project context for AI coding agents
├── RULES.md                    # rules for working in this repo
├── docs/rfcs/                  # design documents
├── notebooks/                  # Colab notebooks, run in order
├── reports/                    # small committed results (csv/json/png)
├── backend/
│   ├── app/                    # config, schemas, scoring, (explain, storage, ...)
│   ├── artifacts/              # feature_spec.json, threshold.json, model_card.json
│   ├── data/                   # replay sample (git-ignored)
│   ├── runtime/                # SQLite log (git-ignored)
│   ├── scripts/check_parity.py
│   ├── tests/
│   └── requirements.txt
└── frontend/                   # React dashboard (planned)
```

Notebooks:

| # | Notebook | Purpose |
|---|---|---|
| 01 | `01_load_merge_eda` | Merge tables, EDA, save Parquet |
| 02 | `02_split` | Chronological split, feature spec |
| 03 | `03_baselines` | Logistic regression, LightGBM, class weights, random forest |
| 04 | `04_lightgbm_tuning` | Three configurations, class weights on the winner |
| 05 | `05_threshold_cost` | Threshold sweep, cost analysis, sensitivity, calibration |
| 06 | `06_final_train_test` | Final model, thresholds, single test evaluation |
| 07 | `07_export_for_backend` | Export artifacts and a 5,000-row replay sample |

---

## Getting started

### A. Reproduce the experiments (Google Colab)

1. Accept the competition rules and download `train_transaction.csv` and `train_identity.csv` from the [Kaggle competition page](https://www.kaggle.com/c/ieee-fraud-detection/data).
2. In Google Drive, create `Financial-Fraud-Detection/dataset/raw/` and upload the two files. Notebooks create the other folders (`dataset/processed`, `models`, `experiments`).
3. Open the notebooks in Colab in order (01 to 07). Each notebook starts by mounting Drive, and passes results to the next through files on Drive, not memory.
4. Expect notebook 04 (about 10 to 25 minutes) and 06 (about 10 minutes) to be the slowest. If Colab runs out of memory, switch to a High-RAM runtime.

Notebook paths assume `/content/drive/MyDrive/Financial-Fraud-Detection`. Change `ROOT` in the setup cell if your folder differs.

### B. Run the backend locally

Requires Python 3.10 or newer.

```bash
git clone https://github.com/<your-username>/fraud-detection-system.git
cd fraud-detection-system/backend

python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

Get the artifacts that are not in git:

1. Download `lgbm_final.txt` from the repository's Releases page <!-- TODO: add release link --> and place it in `backend/artifacts/`.
2. Run notebook 07 in Colab and download `stream_sample.parquet` into `backend/data/`.

Verify that serving reproduces the notebook's scores:

```bash
python scripts/check_parity.py
```

Expected: maximum absolute score difference around 1e-6 or smaller. The script also prints single-row latency and the decision mix.

Once RFC 0001 is implemented, start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

---

## API (planned contract)

Defined in [RFC 0001](docs/rfcs/0001-scoring-service-and-api-contract.md) to [RFC 0003](docs/rfcs/0003-prediction-logging-and-stats.md). Not yet implemented.

| Method | Path | Purpose |
|---|---|---|
| POST | `/predict` | Score one transaction |
| GET | `/health` | Liveness |
| GET | `/model-info` | Model version, thresholds, test metrics |
| GET | `/stats` | Decision counts, latency percentiles, score histogram |
| GET | `/predictions/recent` | Latest predictions, review queue |
| POST | `/simulator/start`, `/simulator/stop`; GET `/simulator/status` | Control the replay |
| GET | `/drift` | Drift status (PSI) |

Example request and response:

```json
// POST /predict
{
  "transaction_id": "T-1001",
  "features": {"TransactionAmt": 59.0, "ProductCD": "W", "card1": 13926}
}

// 200 response
{
  "transaction_id": "T-1001",
  "score": 0.0312,
  "decision": "review",
  "thresholds": {"review": 0.02, "block": 0.4116},
  "model_version": "lgbm-2113-a1b2c3d4",
  "latency_ms": 7.4,
  "ignored_fields": [],
  "reasons": null
}
```

`TransactionAmt` is the only required field. Missing fields are treated as missing values, which the model handles natively.

---

## Design documents (RFCs)

| # | Title |
|---|---|
| [0001](docs/rfcs/0001-scoring-service-and-api-contract.md) | Scoring service and API contract |
| [0002](docs/rfcs/0002-explainability-shap-reasons.md) | Per-transaction explanations (SHAP reasons) |
| [0003](docs/rfcs/0003-prediction-logging-and-stats.md) | Prediction logging and stats |
| [0004](docs/rfcs/0004-stream-simulator.md) | Stream simulator |
| [0005](docs/rfcs/0005-drift-monitoring.md) | Drift monitoring |
| [0006](docs/rfcs/0006-packaging-testing-and-ci.md) | Packaging, testing and CI |
| [0007](docs/rfcs/0007-react-dashboard.md) | React dashboard |
| [0008](docs/rfcs/0008-latency-benchmarking-and-optimization.md) | Latency benchmarking and optimization |

---

## Limitations

- **One dataset, one time window.** Results come from a single public dataset covering about six months of transactions. They do not show how the model would do on another institution's data.
- **Drift is visible in the results.** PR-AUC fell from 0.638 (validation) to 0.555 (test), and the block tier delivered 0.835 precision instead of the 0.90 targeted. Thresholds chosen on older data degrade on newer data, which motivates the drift monitor.
- **Costs are assumptions.** The $100 flat loss, real-amount loss and $5 to $25 review costs are illustrative. Real costs depend on chargebacks, review staffing and customer friction.
- **Scores are not probabilities.** Do not read 0.3 as "30% chance of fraud".
- **Explanations are not causes.** Feature importance and SHAP describe what the model uses. With anonymized features they do not describe why fraud happens.
- **About 16% of validation fraud scored in the lowest bin.** Those cases look normal to the model, so recall has a ceiling at this threshold.
- **The stream is a simulation.** It replays held-out historical data, with labels known immediately. Real systems receive labels days or weeks later.
- **No labeled-data feedback loop or retraining pipeline.**
- **Latency is not yet measured.** The p95 < 50 ms target is a goal, not a result.

## Roadmap

1. Implement the scoring API, explanations, logging and stats (RFCs 0001 to 0003).
2. Stream simulator, then latency benchmark (RFCs 0004, 0008).
3. Reference statistics notebook and drift monitoring (RFC 0005).
4. Tests, Docker and CI (RFC 0006).
5. React dashboard (RFC 0007).
6. Possible extensions: probability calibration, an Isolation Forest as a secondary signal, SMOTE or focal-loss comparison, richer time-based features, label-delay-aware monitoring.

## Working on this repo

- Read [`AGENTS.md`](AGENTS.md) for project context and [`RULES.md`](RULES.md) for the rules (chronological splits, test set used once, no data in git, honest reporting).
- New features start with an RFC, then a branch `rfc-NNNN-name`, then a pull request.
- Commit messages follow `feat(api): ...`, `fix(scoring): ...`, `docs(rfc): ...`, `chore: ...`.

## Data terms and license

- This repository contains **no dataset files and no rows derived from the dataset**. The competition data must be downloaded from Kaggle under its terms.
- The `reports/` folder holds only aggregate results (metrics and charts).
- The trained model file is distributed through GitHub Releases, not in git.
- Code license: <!-- TODO: choose a license (for example MIT) and add a LICENSE file -->

## Acknowledgments

- Vesta Corporation and the IEEE Computational Intelligence Society for the IEEE-CIS Fraud Detection dataset, released through Kaggle.
- The LightGBM, pandas, scikit-learn, FastAPI and React open-source projects.

---

Author: Babar