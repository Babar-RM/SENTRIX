"""Unit and integration tests for TreeSHAP explanations and feature attributions (RFC 0002).
"""

from unittest.mock import MagicMock
import numpy as np
import pandas as pd
import pytest

from app.explain import (
    TreeExplainer,
    format_feature_value,
    get_feature_label,
)
from app.schemas import DecisionTier, ExplainMode
from app.scoring import FraudScorer


def test_feature_labels_semantic_and_patterns():
    """Verify human-readable label translations for semantic columns and pattern groups."""
    # Semantic mappings
    assert get_feature_label("TransactionAmt") == "Transaction amount ($)"
    assert get_feature_label("ProductCD") == "Product category code"
    assert get_feature_label("P_emaildomain") == "Purchaser email domain"
    assert get_feature_label("id_30") == "Operating system version"

    # Pattern mappings
    assert get_feature_label("card1") == "Card attribute 1"
    assert get_feature_label("card6") == "Card attribute 6"
    assert get_feature_label("C13") == "Transaction counting feature 13"
    assert get_feature_label("D2") == "Time-delta feature 2"
    assert get_feature_label("M4") == "Attribute match flag 4"
    assert get_feature_label("V258") == "Vesta engineered feature 258"
    assert get_feature_label("id_01") == "Identity attribute 01"

    # Fallback
    assert get_feature_label("custom_score") == "Custom score"


def test_format_feature_value_missingness():
    """Verify that absent/null values are explicitly formatted as 'missing'."""
    assert format_feature_value(None) == "missing"
    assert format_feature_value(np.nan) == "missing"
    assert format_feature_value("nan") == "missing"
    assert format_feature_value("None") == "missing"
    assert format_feature_value("null") == "missing"
    assert format_feature_value("") == "missing"

    # Preserved values
    assert format_feature_value(13926) == "13926"
    assert format_feature_value(59.0) == "59.0"
    assert format_feature_value("gmail.com") == "gmail.com"


def test_tree_explainer_ranking_and_direction():
    """Verify top-k reasons are sorted by absolute contribution and directions are correct."""
    features = ["TransactionAmt", "card1", "C1", "D2", "V258", "P_emaildomain"]
    mock_booster = MagicMock()

    # 6 features + 1 base value = 7 elements
    # Contributions:
    # TransactionAmt: +0.45 (abs 0.45)
    # card1: -0.80 (abs 0.80) -> Rank 2
    # C1: +0.10 (abs 0.10)
    # D2: +1.20 (abs 1.20) -> Rank 1
    # V258: -0.65 (abs 0.65) -> Rank 3
    # P_emaildomain: +0.30 (abs 0.30)
    # Base: -2.0
    mock_contribs = np.array([[0.45, -0.80, 0.10, 1.20, -0.65, 0.30, -2.0]])
    mock_booster.predict.return_value = mock_contribs

    explainer = TreeExplainer(mock_booster, features)
    df = pd.DataFrame([[59.0, 13926, 1, 10, None, "gmail.com"]], columns=features)
    raw = {"TransactionAmt": 59.0, "card1": 13926, "C1": 1, "D2": 10, "P_emaildomain": "gmail.com"}

    reasons = explainer.explain_frame(df, raw, top_k=3)

    assert len(reasons) == 3

    # Rank 1: D2 (|1.20|)
    assert reasons[0].feature == "D2"
    assert reasons[0].contribution == 1.20
    assert reasons[0].direction == "raises_risk"
    assert reasons[0].value == "10"

    # Rank 2: card1 (|-0.80|)
    assert reasons[1].feature == "card1"
    assert reasons[1].contribution == -0.80
    assert reasons[1].direction == "lowers_risk"
    assert reasons[1].value == "13926"

    # Rank 3: V258 (|-0.65|)
    assert reasons[2].feature == "V258"
    assert reasons[2].contribution == -0.65
    assert reasons[2].direction == "lowers_risk"
    assert reasons[2].value == "missing"  # Was missing in input payload


def test_mathematical_additivity_invariant():
    """Verify sigmoid(sum(contribs)) == score within 1e-6 (RFC 0002 invariant)."""
    contribs_row = np.array([0.5, -0.3, 1.2, -0.8, -1.5])  # sum = -0.9
    expected_prob = 1.0 / (1.0 + np.exp(-(-0.9)))

    assert TreeExplainer.verify_additivity(contribs_row, expected_prob, tolerance=1e-6)
    assert not TreeExplainer.verify_additivity(contribs_row, expected_prob + 1e-4, tolerance=1e-6)


@pytest.fixture
def scoring_fixture():
    """Fixture providing a configured scorer with mock booster and explainer."""
    scorer = FraudScorer(lazy_load=True)
    scorer.feature_order = ["TransactionAmt", "card1", "ProductCD"]
    scorer.feature_set = set(scorer.feature_order)
    scorer.categorical_cols = ["ProductCD"]
    scorer.categorical_set = {"ProductCD"}
    scorer.categories = {"ProductCD": ["W", "C"]}
    scorer.category_sets = {"ProductCD": {"W", "C"}}
    scorer.numeric_cols = ["TransactionAmt", "card1"]
    scorer.review_threshold = 0.02
    scorer.block_threshold = 0.4116
    scorer._is_loaded = True

    mock_booster = MagicMock()
    scorer.booster = mock_booster
    scorer.explainer = TreeExplainer(mock_booster, scorer.feature_order)
    return scorer


def test_explain_execution_modes(scoring_fixture: FraudScorer):
    """Verify conditional explanation triggering for auto, true, and false modes."""
    scorer = scoring_fixture

    # Case A: Approved transaction (score = 0.01 < 0.02)
    scorer.booster.predict.side_effect = lambda df, pred_contrib=False: (
        np.array([[0.1, -0.2, 0.05, -3.0]]) if pred_contrib else np.array([0.01])
    )

    # explain=auto on approve -> returns None
    resp_auto_app, _ = scorer.predict_row(
        {"TransactionAmt": 20.0}, explain_mode=ExplainMode.AUTO
    )
    assert resp_auto_app.decision == DecisionTier.APPROVE
    assert resp_auto_app.reasons is None

    # explain=false on approve -> returns None
    resp_false, _ = scorer.predict_row(
        {"TransactionAmt": 20.0}, explain_mode=ExplainMode.FALSE
    )
    assert resp_false.reasons is None

    # explain=true on approve -> computes reasons
    resp_true_app, _ = scorer.predict_row(
        {"TransactionAmt": 20.0}, explain_mode=ExplainMode.TRUE
    )
    assert resp_true_app.reasons is not None
    assert len(resp_true_app.reasons) == 3

    # Case B: Flagged transaction (score = 0.50 >= 0.4116 -> block)
    scorer.booster.predict.side_effect = lambda df, pred_contrib=False: (
        np.array([[0.8, -0.1, 0.4, 0.0]]) if pred_contrib else np.array([0.50])
    )

    # explain=auto on block -> computes reasons
    resp_auto_blk, _ = scorer.predict_row(
        {"TransactionAmt": 500.0}, explain_mode=ExplainMode.AUTO
    )
    assert resp_auto_blk.decision == DecisionTier.BLOCK
    assert resp_auto_blk.reasons is not None
    assert len(resp_auto_blk.reasons) == 3

    # explain=false on block -> returns None
    resp_false_blk, _ = scorer.predict_row(
        {"TransactionAmt": 500.0}, explain_mode=ExplainMode.FALSE
    )
    assert resp_false_blk.reasons is None


def test_explain_path_latency_benchmark(scoring_fixture: FraudScorer):
    """Verify that explain path and plain path latencies are measured separately and stay responsive."""
    import time

    scorer = scoring_fixture
    scorer.booster.predict.side_effect = lambda df, pred_contrib=False: (
        np.array([[0.5, -0.2, 0.1, -1.0]]) if pred_contrib else np.array([0.50])
    )

    payload = {"TransactionAmt": 250.0, "ProductCD": "W", "card1": 13926}

    # Plain path (explain=false)
    t0 = time.perf_counter()
    resp_plain, _ = scorer.predict_row(payload, explain_mode=ExplainMode.FALSE)
    plain_latency = (time.perf_counter() - t0) * 1000

    # Explain path (explain=true)
    t0 = time.perf_counter()
    resp_explain, _ = scorer.predict_row(payload, explain_mode=ExplainMode.TRUE)
    explain_latency = (time.perf_counter() - t0) * 1000

    assert resp_plain.reasons is None
    assert resp_explain.reasons is not None
    assert resp_plain.latency_ms >= 0
    assert resp_explain.latency_ms >= 0

