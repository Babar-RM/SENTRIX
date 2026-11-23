"""SQLite Write-Ahead Logging (WAL) persistence layer for SENTRIX.

Provides resilient, non-blocking storage of scoring transactions,
satisfying SENTRIX Rule 3.4 (logging failures never interrupt live scoring).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings
from app.schemas import ReasonItem, RecentPredictionItem

logger = logging.getLogger("sentrix.storage")


class PredictionStorage:
    """Thread-safe SQLite storage using WAL mode for transactional audit logs."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or settings.DB_PATH
        self._ensure_db_dir()
        self.init_db()

    def _ensure_db_dir(self) -> None:
        """Create database directory if it does not exist."""
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(
                "Could not create database parent directory %s: %e", self.db_path.parent, e
            )

    def _get_connection(self) -> sqlite3.Connection:
        """Obtain a SQLite connection configured with WAL journal mode and busy timeout."""
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def init_db(self) -> None:
        """Initialize database schema and indexes."""
        try:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS predictions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts_utc TEXT NOT NULL,
                        transaction_id TEXT NOT NULL,
                        transaction_dt INTEGER NULL,
                        amount REAL NOT NULL,
                        score REAL NOT NULL,
                        decision TEXT NOT NULL,
                        latency_ms REAL NOT NULL,
                        model_version TEXT NOT NULL,
                        source TEXT NOT NULL,
                        actual_label INTEGER NULL,
                        reasons_json TEXT NULL,
                        monitor_json TEXT NULL
                    );
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_predictions_ts ON predictions(ts_utc);"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_predictions_decision ON predictions(decision);"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_predictions_source ON predictions(source);"
                )
                conn.commit()
            logger.info("SENTRIX Storage initialized at %s", self.db_path)
        except Exception as e:
            logger.error("Failed to initialize database schema: %s", e)

    def log_prediction(
        self,
        transaction_id: str,
        amount: float,
        score: float,
        decision: str,
        latency_ms: float,
        model_version: str,
        transaction_dt: Optional[int] = None,
        source: str = "api",
        actual_label: Optional[int] = None,
        reasons: Optional[List[ReasonItem]] = None,
        monitor_data: Optional[Dict[str, Any]] = None,
        ts_utc: Optional[str] = None,
    ) -> bool:
        """Best-effort persistence of scoring event. Never raises exceptions (Rule 3.4)."""
        timestamp = ts_utc or datetime.now(timezone.utc).isoformat()
        reasons_json = json.dumps([r.model_dump() for r in reasons]) if reasons else None
        monitor_json = json.dumps(monitor_data) if monitor_data else None

        try:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO predictions (
                        ts_utc, transaction_id, transaction_dt, amount, score,
                        decision, latency_ms, model_version, source,
                        actual_label, reasons_json, monitor_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        timestamp,
                        transaction_id,
                        transaction_dt,
                        amount,
                        score,
                        decision,
                        latency_ms,
                        model_version,
                        source,
                        actual_label,
                        reasons_json,
                        monitor_json,
                    ),
                )
                conn.commit()
            return True
        except Exception as exc:
            # Fault isolation: logging failures must never impede live scoring
            logger.warning(
                "SENTRIX Storage Warning: Could not log prediction for tx %s: %s",
                transaction_id,
                exc,
            )
            return False

    def insert_many(self, records: List[Dict[str, Any]]) -> int:
        """Batch insert multiple prediction records inside a single transaction.

        Used by the stream simulator for micro-batched persistence to minimize WAL locks.
        """
        if not records:
            return 0

        prepared_rows = []
        for r in records:
            ts = r.get("ts_utc") or datetime.now(timezone.utc).isoformat()
            reasons = r.get("reasons")
            reasons_json = (
                json.dumps([x.model_dump() for x in reasons]) if reasons else r.get("reasons_json")
            )
            monitor_data = r.get("monitor_data")
            monitor_json = json.dumps(monitor_data) if monitor_data else r.get("monitor_json")

            prepared_rows.append(
                (
                    ts,
                    r["transaction_id"],
                    r.get("transaction_dt"),
                    float(r["amount"]),
                    float(r["score"]),
                    r["decision"],
                    float(r["latency_ms"]),
                    r["model_version"],
                    r.get("source", "simulator"),
                    r.get("actual_label"),
                    reasons_json,
                    monitor_json,
                )
            )

        try:
            with self._get_connection() as conn:
                conn.executemany(
                    """
                    INSERT INTO predictions (
                        ts_utc, transaction_id, transaction_dt, amount, score,
                        decision, latency_ms, model_version, source,
                        actual_label, reasons_json, monitor_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    prepared_rows,
                )
                conn.commit()
            return len(prepared_rows)
        except Exception as exc:
            logger.warning(
                "SENTRIX Storage Warning: Batch insert failed for %d records: %s", len(records), exc
            )
            return 0

    def get_recent_predictions(
        self,
        limit: int = 50,
        decision: Optional[str] = None,
        since_id: Optional[int] = None,
    ) -> List[RecentPredictionItem]:
        """Query recent scored transactions in reverse chronological order."""
        limit = max(1, min(limit, 200))
        query = "SELECT * FROM predictions WHERE 1=1"
        params: List[Any] = []

        if decision:
            query += " AND decision = ?"
            params.append(decision.lower())

        if since_id is not None:
            query += " AND id > ?"
            params.append(since_id)

        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        results: List[RecentPredictionItem] = []
        try:
            with self._get_connection() as conn:
                rows = conn.execute(query, params).fetchall()
                for row in rows:
                    reasons = None
                    if row["reasons_json"]:
                        try:
                            raw_reasons = json.loads(row["reasons_json"])
                            reasons = [ReasonItem(**r) for r in raw_reasons]
                        except Exception:
                            reasons = None

                    results.append(
                        RecentPredictionItem(
                            id=row["id"],
                            ts_utc=row["ts_utc"],
                            transaction_id=row["transaction_id"],
                            transaction_dt=row["transaction_dt"],
                            amount=float(row["amount"]),
                            score=float(row["score"]),
                            decision=row["decision"],
                            latency_ms=float(row["latency_ms"]),
                            model_version=row["model_version"],
                            source=row["source"],
                            actual_label=row["actual_label"],
                            reasons=reasons,
                        )
                    )
        except Exception as exc:
            logger.error("Failed to query recent predictions: %s", exc)

        return results

    def get_monitor_records(
        self, limit: int = 1000, source: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Query recent prediction rows containing score, decision, amount, and monitor_json.

        Used for real-time PSI drift monitoring (RFC 0005).
        """
        limit = max(100, min(limit, 5000))
        query = "SELECT score, decision, amount, monitor_json FROM predictions WHERE 1=1"
        params: List[Any] = []

        if source:
            query += " AND source = ?"
            params.append(source.lower())

        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        records: List[Dict[str, Any]] = []
        try:
            with self._get_connection() as conn:
                rows = conn.execute(query, params).fetchall()
                for row in rows:
                    records.append(
                        {
                            "score": float(row["score"]),
                            "decision": row["decision"],
                            "amount": float(row["amount"]),
                            "monitor_json": row["monitor_json"],
                        }
                    )
        except Exception as exc:
            logger.error("Failed to query monitor records: %s", exc)

        return records

    def reset_predictions(self) -> int:
        """Clear all records from predictions table. Gated by admin credentials."""
        try:
            conn = self._get_connection()
            try:
                count = conn.execute("SELECT COUNT(*) FROM predictions;").fetchone()[0]
                conn.execute("DELETE FROM predictions;")
                conn.commit()
                conn.isolation_level = None
                conn.execute("VACUUM;")
            finally:
                conn.close()
            logger.info("Cleared %d prediction records from database.", count)
            return count
        except Exception as exc:
            logger.error("Failed to clear predictions table: %s", exc)
            raise
