"""Unit and integration tests for the stream simulator replay engine (RFC 0004).
"""

import time
from pathlib import Path
from unittest.mock import MagicMock
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.explain import TreeExplainer
from app.main import app
from app.schemas import SimulatorState
from app.scoring import FraudScorer
from app.simulator import StreamSimulator
from app.storage import PredictionStorage


@pytest.fixture
def mock_scorer():
    """Create a configured mock FraudScorer."""
    scorer = FraudScorer(lazy_load=True)
    scorer.feature_order = ["TransactionAmt", "ProductCD", "card1"]
    scorer.feature_set = set(scorer.feature_order)
    scorer.categorical_cols = ["ProductCD"]
    scorer.categorical_set = {"ProductCD"}
    scorer.categories = {"ProductCD": ["W", "C"]}
    scorer.category_sets = {"ProductCD": {"W", "C"}}
    scorer.numeric_cols = ["TransactionAmt", "card1"]
    scorer.review_threshold = 0.02
    scorer.block_threshold = 0.4116
    scorer.best_iteration = 2113
    scorer.model_version = "lgbm-2113-testsim"
    scorer._is_loaded = True

    mock_booster = MagicMock()
    mock_booster.predict.side_effect = lambda df, pred_contrib=False: (
        np.array([[0.1, -0.2, 0.05, -2.0]]) if pred_contrib else np.array([0.015])
    )
    scorer.booster = mock_booster
    scorer.explainer = TreeExplainer(mock_booster, scorer.feature_order)
    return scorer


@pytest.fixture
def sample_dataframe() -> pd.DataFrame:
    """Synthetic stream sample dataset mimicking stream_sample.parquet."""
    n = 60
    return pd.DataFrame(
        {
            "TransactionAmt": [50.0 + i for i in range(n)],
            "ProductCD": ["W" if i % 2 == 0 else "C" for i in range(n)],
            "card1": [10000 + i for i in range(n)],
            "TransactionDT": [86400 + i * 10 for i in range(n)],
            "isFraud": [1 if i % 5 == 0 else 0 for i in range(n)],
            "notebook_score": [0.015 for _ in range(n)],
        }
    )


def test_simulator_lifecycle_and_state_transitions(
    tmp_path: Path, mock_scorer: FraudScorer, sample_dataframe: pd.DataFrame
):
    """Verify state transitions: idle -> running -> stopped (RFC 0004 criteria 1)."""
    db_file = tmp_path / "sim_test.db"
    storage = PredictionStorage(db_file)

    simulator = StreamSimulator(
        scorer=mock_scorer,
        storage=storage,
        sample_df=sample_dataframe,
    )

    # Initial state
    status_0 = simulator.get_status()
    assert status_0.state == SimulatorState.IDLE
    assert status_0.sent == 0
    assert status_0.total == 0

    # Start simulator at 20 tx/s
    simulator.start(rate_per_sec=20, loop=False, start_index=0)
    time.sleep(0.15)
    status_1 = simulator.get_status()
    assert status_1.state == SimulatorState.RUNNING
    assert status_1.sent > 0
    assert status_1.total == len(sample_dataframe)

    # Stop simulator
    simulator.stop()
    status_2 = simulator.get_status()
    assert status_2.state == SimulatorState.STOPPED


def test_concurrency_guard_raises_on_double_start(
    tmp_path: Path, mock_scorer: FraudScorer, sample_dataframe: pd.DataFrame
):
    """Verify Rule: only one simulator active at a time; duplicate start raises RuntimeError."""
    db_file = tmp_path / "sim_concurrent.db"
    storage = PredictionStorage(db_file)

    simulator = StreamSimulator(
        scorer=mock_scorer,
        storage=storage,
        sample_df=sample_dataframe,
    )

    simulator.start(rate_per_sec=10, loop=True)
    try:
        with pytest.raises(RuntimeError) as exc:
            simulator.start(rate_per_sec=10)
        assert "already running" in str(exc.value).lower()
    finally:
        simulator.stop()


def test_simulator_persistence_and_label_tracking(
    tmp_path: Path, mock_scorer: FraudScorer, sample_dataframe: pd.DataFrame
):
    """Verify that records are persisted to SQLite with ground-truth labels and simulator source."""
    db_file = tmp_path / "sim_persist.db"
    storage = PredictionStorage(db_file)

    # Use a small 20-row sample
    sub_df = sample_dataframe.iloc[:20].copy()
    simulator = StreamSimulator(
        scorer=mock_scorer,
        storage=storage,
        sample_df=sub_df,
    )

    # Run at high rate to finish quickly
    simulator.start(rate_per_sec=100, loop=False)
    time.sleep(0.35)
    simulator.stop()

    records = storage.get_recent_predictions(limit=100)
    assert len(records) > 0
    for r in records:
        assert r.source == "simulator"
        assert r.transaction_id.startswith("SIM-")
        assert r.actual_label in (0, 1)


def test_amount_multiplier_perturbation(
    tmp_path: Path, mock_scorer: FraudScorer, sample_dataframe: pd.DataFrame
):
    """Verify that amount_multiplier != 1.0 tags records as simulator_perturbed."""
    db_file = tmp_path / "sim_perturb.db"
    storage = PredictionStorage(db_file)

    sub_df = sample_dataframe.iloc[:10].copy()
    simulator = StreamSimulator(
        scorer=mock_scorer,
        storage=storage,
        sample_df=sub_df,
    )

    simulator.start(rate_per_sec=100, amount_multiplier=3.0, loop=False)
    time.sleep(0.2)
    simulator.stop()

    records = storage.get_recent_predictions(limit=20)
    assert len(records) > 0
    for r in records:
        assert r.source == "simulator_perturbed"


def test_api_simulator_endpoints(
    tmp_path: Path, mock_scorer: FraudScorer, sample_dataframe: pd.DataFrame
):
    """Verify FastAPI routes for /simulator/start, /simulator/stop, /simulator/status."""
    db_file = tmp_path / "sim_api.db"
    storage = PredictionStorage(db_file)
    simulator = StreamSimulator(
        scorer=mock_scorer,
        storage=storage,
        sample_df=sample_dataframe,
    )

    app.state.scorer = mock_scorer
    app.state.storage = storage
    app.state.simulator = simulator

    with TestClient(app, raise_server_exceptions=False) as client:
        client.app.state.scorer = mock_scorer
        client.app.state.storage = storage
        client.app.state.simulator = simulator

        # Initial status
        res_init = client.get("/simulator/status")
        assert res_init.status_code == 200
        assert res_init.json()["state"] == "idle"

        # Start run
        start_payload = {"rate_per_sec": 10, "loop": True, "amount_multiplier": 1.0}
        res_start = client.post("/simulator/start", json=start_payload)
        assert res_start.status_code == 200
        assert res_start.json()["state"] == "running"

        # Concurrency check -> 409 Conflict
        res_conflict = client.post("/simulator/start", json=start_payload)
        assert res_conflict.status_code == 409
        assert "already running" in res_conflict.json()["detail"].lower()

        # Stop run
        res_stop = client.post("/simulator/stop")
        assert res_stop.status_code == 200
        assert res_stop.json()["state"] == "stopped"
