"""Pytest global configuration and fixtures for SENTRIX test suite (RFC 0006).

Establishes the dual-tier testing strategy:
- Fast / Mock CI Tests (Default): Uses synthetic LightGBM fixtures with zero external assets.
- Model Tests (`@pytest.mark.model`): Evaluates full 2,113-tree weights and parquet sample when present.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List
from unittest.mock import MagicMock

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest
from app.config import settings
from app.explain import TreeExplainer
from app.scoring import FraudScorer


def pytest_configure(config: pytest.Config) -> None:
    """Register custom marker for heavy model tests."""
    config.addinivalue_line(
        "markers",
        "model: Mark test as requiring full 2,113-tree production LightGBM weights and stream parquet sample.",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: List[pytest.Item]) -> None:
    """Auto-mark parity tests with @pytest.mark.model and apply auto-skip when assets are absent."""
    has_model_assets = (
        settings.MODEL_PATH.exists()
        and settings.FEATURE_SPEC_PATH.exists()
        and settings.THRESHOLD_PATH.exists()
        and settings.STREAM_SAMPLE_PATH.exists()
    )

    skip_model = pytest.mark.skip(
        reason="Model assets not present in local workspace (lgbm_final.txt or stream_sample.parquet)."
    )

    for item in items:
        # Mark all tests in test_parity as model tests
        if "test_parity" in item.nodeid:
            item.add_marker(pytest.mark.model)

        if "model" in item.keywords and not has_model_assets:
            item.add_marker(skip_model)


# ---------------------------------------------------------------------------
# Synthetic CI Fixtures (Lightweight, No External Downloads)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def synthetic_model_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Train a tiny, valid 3-tree LightGBM model and export complete test artifacts.

    Enables end-to-end inference, TreeSHAP explanation, and scoring without binary downloads.
    """
    art_dir = tmp_path_factory.mktemp("synthetic_artifacts")

    # Define minimal feature space
    feature_order = ["TransactionAmt", "card1", "addr1", "ProductCD"]
    categorical_cols = ["ProductCD"]
    numeric_cols = ["TransactionAmt", "card1", "addr1"]
    categories = {"ProductCD": ["W", "C", "R"]}

    # Create synthetic training dataset
    df = pd.DataFrame(
        {
            "TransactionAmt": [15.0, 50.0, 120.0, 30.0, 85.0, 200.0, 45.0, 300.0],
            "card1": [1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000],
            "addr1": [100.0, 200.0, 300.0, 150.0, 250.0, 350.0, 180.0, 280.0],
            "ProductCD": pd.Categorical(
                ["W", "C", "R", "W", "C", "R", "W", "C"], categories=["W", "C", "R"]
            ),
        }
    )
    y = np.array([0, 1, 0, 0, 1, 1, 0, 1])

    train_data = lgb.Dataset(df, label=y, categorical_feature=["ProductCD"])
    params = {
        "objective": "binary",
        "learning_rate": 0.1,
        "num_leaves": 4,
        "verbosity": -1,
        "min_child_samples": 2,
    }
    booster = lgb.train(params, train_data, num_boost_round=3)

    # 1. Export model weights
    model_path = art_dir / "lgbm_final.txt"
    booster.save_model(str(model_path))

    # 2. Export feature_spec.json
    spec_path = art_dir / "feature_spec.json"
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "feature_order": feature_order,
                "categorical_cols": categorical_cols,
                "numeric_cols": numeric_cols,
                "categories": categories,
            },
            f,
            indent=2,
        )

    # 3. Export threshold.json
    thresh_path = art_dir / "threshold.json"
    with open(thresh_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "review_threshold": 0.02,
                "block_threshold": 0.4116,
                "best_iteration": 3,
            },
            f,
            indent=2,
        )

    # 4. Export model_card.json
    card_path = art_dir / "model_card.json"
    with open(card_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "model_version": "lgbm-synthetic-ci",
                "model_type": "LightGBM Classifier (Synthetic Fixture)",
                "num_trees": 3,
                "features": len(feature_order),
            },
            f,
            indent=2,
        )

    return art_dir


@pytest.fixture
def synthetic_scorer(synthetic_model_dir: Path) -> FraudScorer:
    """Construct a live FraudScorer instance backed by the synthetic CI booster."""
    scorer = FraudScorer(
        model_path=synthetic_model_dir / "lgbm_final.txt",
        feature_spec_path=synthetic_model_dir / "feature_spec.json",
        threshold_path=synthetic_model_dir / "threshold.json",
        model_card_path=synthetic_model_dir / "model_card.json",
        lazy_load=False,
    )
    return scorer


@pytest.fixture
def mock_scorer() -> FraudScorer:
    """Mock FraudScorer instance for isolated route unit tests."""
    scorer = FraudScorer(lazy_load=True)
    scorer.feature_order = ["TransactionAmt", "ProductCD", "card1"]
    scorer.feature_set = set(scorer.feature_order)
    scorer.categorical_cols = ["ProductCD"]
    scorer.categorical_set = {"ProductCD"}
    scorer.categories = {"ProductCD": ["W", "C", "R"]}
    scorer.category_sets = {"ProductCD": {"W", "C", "R"}}
    scorer.numeric_cols = ["TransactionAmt", "card1"]
    scorer.review_threshold = 0.02
    scorer.block_threshold = 0.4116
    scorer.best_iteration = 2113
    scorer.model_version = "lgbm-2113-testmock"
    scorer._is_loaded = True

    mock_booster = MagicMock()
    mock_booster.predict.side_effect = lambda df, pred_contrib=False: (
        np.array([[0.3, -0.1, 0.2, -2.5]]) if pred_contrib else np.array([0.015])
    )
    scorer.booster = mock_booster
    scorer.explainer = TreeExplainer(mock_booster, scorer.feature_order)
    return scorer
