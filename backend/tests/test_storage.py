"""Unit tests for SENTRIX SQLite storage and persistence resilience (RFC 0003)."""

import sqlite3
from pathlib import Path
import sqlite3

import pytest
from app.schemas import ReasonItem
from app.storage import PredictionStorage


@pytest.fixture
def temp_storage(tmp_path: Path) -> PredictionStorage:
    """Fixture providing a PredictionStorage instance backed by a temporary SQLite file."""
    db_file = tmp_path / "test_predictions.db"
    return PredictionStorage(db_file)


def test_storage_initialization_and_wal_mode(temp_storage: PredictionStorage):
    """Verify that database initializes schema and sets WAL journal mode."""
    with temp_storage._get_connection() as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        # In SQLite on Windows WAL or memory mode is enabled
        assert mode.lower() in ("wal", "memory")

        # Verify table existence
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='predictions';"
        ).fetchall()
        assert len(tables) == 1


def test_log_prediction_and_query_recent(temp_storage: PredictionStorage):
    """Verify inserting predictions and retrieving recent records."""
    reasons = [
        ReasonItem(
            feature="card1",
            label="Card attribute 1",
            value="13926",
            contribution=0.85,
            direction="raises_risk",
        )
    ]

    success = temp_storage.log_prediction(
        transaction_id="tx_store_01",
        transaction_dt=86400,
        amount=120.0,
        score=0.15,
        decision="review",
        latency_ms=12.5,
        model_version="lgbm-2113-test",
        source="api",
        actual_label=1,
        reasons=reasons,
    )
    assert success is True

    # Query recent records
    recent = temp_storage.get_recent_predictions(limit=10)
    assert len(recent) == 1
    item = recent[0]
    assert item.transaction_id == "tx_store_01"
    assert item.amount == 120.0
    assert item.score == 0.15
    assert item.decision == "review"
    assert item.actual_label == 1
    assert item.reasons is not None
    assert len(item.reasons) == 1
    assert item.reasons[0].feature == "card1"


def test_query_filtering_by_decision_and_since_id(temp_storage: PredictionStorage):
    """Verify query filters for operational tier and since_id incremental polling."""
    temp_storage.log_prediction("tx_1", 50.0, 0.01, "approve", 5.0, "v1")
    temp_storage.log_prediction("tx_2", 150.0, 0.05, "review", 6.0, "v1")
    temp_storage.log_prediction("tx_3", 500.0, 0.85, "block", 7.0, "v1")
    temp_storage.log_prediction("tx_4", 75.0, 0.03, "review", 5.5, "v1")

    # Filter by review decision
    reviews = temp_storage.get_recent_predictions(decision="review")
    assert len(reviews) == 2
    assert all(r.decision == "review" for r in reviews)

    # Polling filter: since_id > 2
    incremental = temp_storage.get_recent_predictions(since_id=2)
    assert len(incremental) == 2
    assert {r.transaction_id for r in incremental} == {"tx_3", "tx_4"}


def test_reset_predictions(temp_storage: PredictionStorage):
    """Verify truncating database records."""
    temp_storage.log_prediction("tx_a", 10.0, 0.01, "approve", 5.0, "v1")
    temp_storage.log_prediction("tx_b", 20.0, 0.01, "approve", 5.0, "v1")

    assert len(temp_storage.get_recent_predictions()) == 2
    cleared = temp_storage.reset_predictions()
    assert cleared == 2
    assert len(temp_storage.get_recent_predictions()) == 0


def test_storage_resilience_on_database_error(tmp_path: Path):
    """Verify Rule 3.4: Storage write failures never raise exceptions and return False."""
    # Point storage to an invalid read-only directory path to simulate write error
    invalid_db_path = tmp_path / "non_existent_folder" / "sub" / "readonly.db"
    storage = PredictionStorage(invalid_db_path)

    # Force error by sabotaging connection getter
    storage._get_connection = lambda: (_ for _ in ()).throw(sqlite3.OperationalError("Disk locked"))

    # Must not raise an exception; must return False
    result = storage.log_prediction("tx_fail", 100.0, 0.5, "block", 10.0, "v1")
    assert result is False
