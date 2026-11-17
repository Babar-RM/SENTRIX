"""Application configuration and filesystem path definitions for SENTRIX.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


# Base Directory paths
APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent

ARTIFACTS_DIR = BACKEND_DIR / "artifacts"
DATA_DIR = BACKEND_DIR / "data"
RUNTIME_DIR = BACKEND_DIR / "runtime"


class Settings(BaseSettings):
    """SENTRIX runtime configuration loaded from environment or defaults."""

    # Project metadata
    PROJECT_NAME: str = "SENTRIX Fraud Detection Engine"
    API_V1_PREFIX: str = ""
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Server settings
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Model and artifacts
    MODEL_PATH: Path = ARTIFACTS_DIR / "lgbm_final.txt"
    FEATURE_SPEC_PATH: Path = ARTIFACTS_DIR / "feature_spec.json"
    THRESHOLD_PATH: Path = ARTIFACTS_DIR / "threshold.json"
    MODEL_CARD_PATH: Path = ARTIFACTS_DIR / "model_card.json"
    MONITORED_FEATURES_PATH: Path = ARTIFACTS_DIR / "monitored_features.json"
    REFERENCE_STATS_PATH: Path = ARTIFACTS_DIR / "reference_stats.json"

    # Runtime and stream paths
    DB_PATH: Path = RUNTIME_DIR / "predictions.db"
    STREAM_SAMPLE_PATH: Path = DATA_DIR / "stream_sample.parquet"

    # Operational controls
    ALLOW_ADMIN_RESET: bool = False
    SIM_MAX_RATE: int = 100
    DRIFT_CACHE_TTL_SEC: int = 10
    DRIFT_MIN_SAMPLE_SIZE: int = 300

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
