"""SENTRIX Golden Parity Verification Script.

Verifies that online inference in `backend/app/scoring.py` reproduces
the offline training notebook predictions within an absolute tolerance of 1e-6,
strictly upholding SENTRIX Rule 3.3.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

# Add backend directory to path so script can run from anywhere
SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from app.config import settings  # noqa: E402
from app.scoring import FraudScorer  # noqa: E402

PARITY_TOLERANCE = 1e-6


def run_parity_check() -> int:
    """Execute parity verification between offline notebook outputs and online scorer."""
    print("=" * 70)
    print("SENTRIX Inference Parity Verification")
    print("=" * 70)

    sample_path = settings.STREAM_SAMPLE_PATH
    model_path = settings.MODEL_PATH
    feature_spec_path = settings.FEATURE_SPEC_PATH
    threshold_path = settings.THRESHOLD_PATH

    # Check artifact prerequisites
    missing_artifacts = []
    if not sample_path.exists():
        missing_artifacts.append(f"Stream test sample ({sample_path})")
    if not model_path.exists():
        missing_artifacts.append(f"Model booster weights ({model_path})")
    if not feature_spec_path.exists():
        missing_artifacts.append(f"Feature specification ({feature_spec_path})")
    if not threshold_path.exists():
        missing_artifacts.append(f"Threshold configuration ({threshold_path})")

    if missing_artifacts:
        print("\n[BLOCKED] Cannot run full parity check: Missing required artifacts:")
        for m in missing_artifacts:
            print(f"  - {m}")
        print("\nResolution steps:")
        print("  1. Download 'lgbm_final.txt' from GitHub Releases into 'backend/artifacts/'.")
        print("  2. Copy 'feature_spec.json' into 'backend/artifacts/'.")
        print(
            "  3. Run 'notebooks/07_export_for_backend.ipynb' to export 'stream_sample.parquet'.\n"
        )
        return 2

    # Initialize online scorer
    print("\n[1/3] Loading online FraudScorer and LightGBM model weights...")
    t0 = time.perf_counter()
    scorer = FraudScorer(lazy_load=False)
    print(f"      Scorer initialized in {(time.perf_counter() - t0) * 1000:.1f} ms.")
    print(f"      Model version: {scorer.model_version}")

    # Load stream sample
    print(f"\n[2/3] Loading held-out test sample from {sample_path.name}...")
    sample_df = pd.read_parquet(sample_path)
    n_rows = len(sample_df)
    print(f"      Loaded {n_rows:,} records.")

    if "notebook_score" not in sample_df.columns:
        print("[ERROR] Sample does not contain 'notebook_score' reference column.")
        return 1

    expected_scores = sample_df["notebook_score"].values

    # Score sequentially to simulate real-time API scoring
    print(f"\n[3/3] Scoring {n_rows:,} rows through feature alignment & inference engine...")
    backend_scores = np.zeros(n_rows, dtype=np.float64)
    latencies = []

    for i in range(n_rows):
        row_dict = sample_df.iloc[i].to_dict()
        t_start = time.perf_counter()
        resp, _ = scorer.predict_row(row_dict, transaction_id=f"parity_{i}")
        latencies.append((time.perf_counter() - t_start) * 1000)
        backend_scores[i] = resp.score

    # Compute parity discrepancies
    abs_diffs = np.abs(expected_scores - backend_scores)
    max_diff = float(np.max(abs_diffs))
    mean_diff = float(np.mean(abs_diffs))
    violations = int(np.sum(abs_diffs > PARITY_TOLERANCE))

    p50_latency = float(np.percentile(latencies, 50))
    p95_latency = float(np.percentile(latencies, 95))
    p99_latency = float(np.percentile(latencies, 99))

    print("\n" + "-" * 70)
    print("PARITY VERIFICATION METRICS")
    print("-" * 70)
    print(f"Records Evaluated:         {n_rows:,}")
    print(f"Max Absolute Difference:   {max_diff:.8e} (tolerance: {PARITY_TOLERANCE:.1e})")
    print(f"Mean Absolute Difference:  {mean_diff:.8e}")
    print(f"Violations (> 1e-6):       {violations}")
    print(f"p50 Scoring Latency:       {p50_latency:.2f} ms")
    print(f"p95 Scoring Latency:       {p95_latency:.2f} ms (budget: < 50.0 ms)")
    print(f"p99 Scoring Latency:       {p99_latency:.2f} ms")
    print("-" * 70)

    if violations == 0 and max_diff <= PARITY_TOLERANCE:
        print("[PASS] Golden inference parity verified successfully.")
        return 0
    else:
        print(f"[FAIL] Parity check failed with {violations} score discrepancies.")
        return 1


if __name__ == "__main__":
    sys.exit(run_parity_check())
