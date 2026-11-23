"""Background stream replay simulator for SENTRIX (RFC 0004).

Simulates real-time card authorization traffic by pacing held-out test transactions
through the production scoring pipeline and recording ground-truth labels.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from app.config import settings
from app.schemas import ExplainMode, SimulatorState, SimulatorStatusResponse
from app.scoring import FraudScorer
from app.service import process_transaction
from app.storage import PredictionStorage

logger = logging.getLogger("sentrix.simulator")


class StreamSimulator:
    """Thread-safe, rate-controlled streaming transaction simulator."""

    def __init__(
        self,
        scorer: FraudScorer,
        storage: PredictionStorage,
        sample_path: Optional[Path] = None,
        sample_df: Optional[pd.DataFrame] = None,
    ) -> None:
        self.scorer = scorer
        self.storage = storage
        self.sample_path = sample_path or settings.STREAM_SAMPLE_PATH
        self._custom_df = sample_df

        self.state: SimulatorState = SimulatorState.IDLE
        self.sent: int = 0
        self.total: int = 0
        self.rate_per_sec: int = 5
        self.pass_count: int = 0
        self.amount_multiplier: float = 1.0
        self.started_at: Optional[str] = None

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _load_data(self) -> pd.DataFrame:
        """Load stream sample data, either from custom injection or parquet file."""
        if self._custom_df is not None:
            return self._custom_df.copy()

        if not self.sample_path.exists():
            raise FileNotFoundError(
                f"Stream sample file not found at {self.sample_path}. "
                "Run notebooks/07_export_for_backend.ipynb to export stream_sample.parquet."
            )

        return pd.read_parquet(self.sample_path)

    def start(
        self,
        rate_per_sec: int = 5,
        loop: bool = False,
        start_index: int = 0,
        amount_multiplier: float = 1.0,
    ) -> None:
        """Initiate background streaming simulation thread."""
        with self._lock:
            if self.state == SimulatorState.RUNNING or (self._thread and self._thread.is_alive()):
                raise RuntimeError("Simulator is already running.")

            df = self._load_data()
            self.total = len(df)
            if self.total == 0:
                raise ValueError("Stream sample dataset is empty.")

            rate_per_sec = max(1, min(rate_per_sec, settings.SIM_MAX_RATE))
            self.rate_per_sec = rate_per_sec
            self.amount_multiplier = float(amount_multiplier)
            self.sent = 0
            self.pass_count = 0
            self.started_at = datetime.now(timezone.utc).isoformat()
            self.state = SimulatorState.RUNNING
            self._stop_event.clear()

            self._thread = threading.Thread(
                target=self._run_loop,
                args=(df, rate_per_sec, loop, start_index, self.amount_multiplier),
                name="sentrix-stream-simulator",
                daemon=True,
            )
            self._thread.start()
            logger.info(
                "SENTRIX Simulator started: rate=%d tx/s, loop=%s, multiplier=%.2f, total=%d",
                rate_per_sec,
                loop,
                amount_multiplier,
                self.total,
            )

    def stop(self) -> None:
        """Signal background replay thread to stop and flush buffers."""
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                if self.state == SimulatorState.RUNNING:
                    self.state = SimulatorState.STOPPED
                return

            self._stop_event.set()

        # Join outside lock to prevent blocking status readers
        if self._thread:
            self._thread.join(timeout=3.0)

        with self._lock:
            self.state = SimulatorState.STOPPED
            logger.info("SENTRIX Simulator stopped after processing %d records.", self.sent)

    def get_status(self) -> SimulatorStatusResponse:
        """Return thread-safe snapshot of active simulator state."""
        with self._lock:
            # Check if thread finished naturally
            if (
                self.state == SimulatorState.RUNNING
                and self._thread
                and not self._thread.is_alive()
            ):
                self.state = SimulatorState.FINISHED

            return SimulatorStatusResponse(
                state=self.state,
                sent=self.sent,
                total=self.total,
                rate_per_sec=self.rate_per_sec,
                pass_count=self.pass_count,
                amount_multiplier=self.amount_multiplier,
                started_at=self.started_at,
            )

    def _run_loop(
        self,
        df: pd.DataFrame,
        rate_per_sec: int,
        loop: bool,
        start_index: int,
        amount_multiplier: float,
    ) -> None:
        """Internal playback loop paced with monotonic clock to prevent drift."""
        buffer: List[Dict[str, Any]] = []
        last_flush_time = time.perf_counter()
        source_tag = "simulator_perturbed" if amount_multiplier != 1.0 else "simulator"
        pass_num = 0
        current_index = start_index % len(df) if len(df) > 0 else 0

        interval = 1.0 / rate_per_sec
        start_perf = time.perf_counter()
        sent_in_run = 0

        try:
            while not self._stop_event.is_set():
                if current_index >= len(df):
                    if loop:
                        pass_num += 1
                        with self._lock:
                            self.pass_count = pass_num
                        current_index = 0
                    else:
                        break

                row = df.iloc[current_index].to_dict()
                current_index += 1

                # Extract and isolate ground truth labels
                raw_label = row.get("isFraud")
                actual_label = (
                    int(raw_label) if raw_label is not None and not pd.isna(raw_label) else None
                )

                # Clean features (Rule: never leak isFraud or notebook_score to model)
                features = {k: v for k, v in row.items() if k not in ("isFraud", "notebook_score")}

                # Apply synthetic perturbation if specified
                if amount_multiplier != 1.0 and "TransactionAmt" in features:
                    try:
                        features["TransactionAmt"] = (
                            float(features["TransactionAmt"]) * amount_multiplier
                        )
                    except (ValueError, TypeError):
                        pass

                tx_id = f"SIM-{pass_num:02d}-{current_index:05d}"

                # Score through unified production pipeline
                _, log_record = process_transaction(
                    scorer=self.scorer,
                    raw_features=features,
                    transaction_id=tx_id,
                    source=source_tag,
                    actual_label=actual_label,
                    explain_mode=ExplainMode.AUTO,
                )

                buffer.append(log_record)
                sent_in_run += 1
                with self._lock:
                    self.sent = sent_in_run

                # Micro-batch flush every 50 records or 250 ms
                now = time.perf_counter()
                if len(buffer) >= 50 or (now - last_flush_time) >= 0.25:
                    self.storage.insert_many(buffer)
                    buffer.clear()
                    last_flush_time = now

                # Monotonic pacing
                expected_next = start_perf + (sent_in_run * interval)
                time_to_wait = expected_next - time.perf_counter()
                if time_to_wait > 0:
                    if self._stop_event.wait(timeout=time_to_wait):
                        break

        except Exception as exc:
            logger.error("Unhandled exception in simulator worker thread: %s", exc, exc_info=True)
        finally:
            # Flush any remaining buffer
            if buffer:
                try:
                    self.storage.insert_many(buffer)
                    buffer.clear()
                except Exception as e:
                    logger.warning("Could not flush simulator buffer on exit: %s", e)

            with self._lock:
                if self._stop_event.is_set():
                    self.state = SimulatorState.STOPPED
                else:
                    self.state = SimulatorState.FINISHED
