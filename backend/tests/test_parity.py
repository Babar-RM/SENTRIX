"""Parity test asserting exact score alignment between training notebook and backend.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from app.config import settings
from app.scoring import FraudScorer

PARITY_TOLERANCE = 1e-6


def test_offline_online_inference_parity():
    """Verify that backend inference matches offline test predictions within 1e-6 (Rule 3.3)."""
    if (
        not settings.STREAM_SAMPLE_PATH.exists()
        or not settings.MODEL_PATH.exists()
        or not settings.FEATURE_SPEC_PATH.exists()
        or not settings.THRESHOLD_PATH.exists()
    ):
        pytest.skip("Parity test skipped: Model weights or stream sample not present in local workspace.")

    scorer = FraudScorer(lazy_load=False)
    sample_df = pd.read_parquet(settings.STREAM_SAMPLE_PATH)

    assert "notebook_score" in sample_df.columns, "Sample missing notebook_score column"
    expected = sample_df["notebook_score"].values

    backend_scores = np.zeros(len(sample_df))
    for i in range(len(sample_df)):
        row_dict = sample_df.iloc[i].to_dict()
        resp, _ = scorer.predict_row(row_dict)
        backend_scores[i] = resp.score

    abs_diff = np.abs(expected - backend_scores)
    max_diff = np.max(abs_diff)
    violations = np.sum(abs_diff > PARITY_TOLERANCE)

    assert violations == 0, f"{violations} rows exceeded parity tolerance of {PARITY_TOLERANCE}"
    assert max_diff <= PARITY_TOLERANCE, f"Max difference {max_diff:.8e} exceeded tolerance"
