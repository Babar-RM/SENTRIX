"""Tests for the SENTRIX latency benchmarking harness (RFC 0008).

Validates that the benchmark module's core utilities work correctly
without requiring production model artifacts.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

# Ensure backend is on path
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))


class TestLatencyResult:
    """Unit tests for the LatencyResult data class."""

    def test_percentile_calculations(self) -> None:
        """Verify percentile computations from known latency distributions."""
        from scripts.benchmark import LatencyResult

        # Uniform distribution: 1.0, 2.0, ..., 100.0 ms
        result = LatencyResult(
            label="test",
            iterations=100,
            latencies_ms=[float(i) for i in range(1, 101)],
        )

        assert result.p50 == pytest.approx(50.5, abs=0.5)
        assert result.p90 == pytest.approx(90.5, abs=1.0)
        assert result.p95 == pytest.approx(95.5, abs=1.0)
        assert result.p99 == pytest.approx(99.5, abs=1.0)
        assert result.min_ms == 1.0
        assert result.max_ms == 100.0
        assert result.mean_ms == pytest.approx(50.5, abs=0.1)

    def test_to_dict_structure(self) -> None:
        """Verify to_dict returns all required keys."""
        from scripts.benchmark import LatencyResult

        result = LatencyResult(
            label="test-bench",
            iterations=50,
            latencies_ms=[5.0] * 50,
        )
        d = result.to_dict()

        required_keys = {
            "label",
            "iterations",
            "p50_ms",
            "p90_ms",
            "p95_ms",
            "p99_ms",
            "min_ms",
            "max_ms",
            "mean_ms",
            "std_ms",
        }
        assert required_keys == set(d.keys())
        assert d["label"] == "test-bench"
        assert d["iterations"] == 50
        assert d["p50_ms"] == 5.0
        assert d["std_ms"] == 0.0  # All identical values


class TestSystemContext:
    """Unit tests for system context capture."""

    def test_system_context_keys(self) -> None:
        """Verify system context returns expected metadata keys."""
        from scripts.benchmark import get_system_context

        ctx = get_system_context()

        required_keys = {
            "platform",
            "cpu",
            "cpu_count_logical",
            "python_version",
            "lightgbm_version",
            "numpy_version",
            "pandas_version",
            "timestamp_utc",
        }
        assert required_keys.issubset(set(ctx.keys()))
        assert ctx["python_version"] == sys.version.split()[0]


class TestReportGeneration:
    """Unit tests for Markdown report generation."""

    def test_generate_report_creates_file(self, tmp_path: Path) -> None:
        """Verify report generation writes a valid Markdown file."""
        from scripts.benchmark import LatencyResult, generate_report

        system_ctx = {
            "platform": "test-platform",
            "cpu": "test-cpu",
            "cpu_count_logical": "4",
            "cpu_count_physical": "2",
            "ram_gb": "16.0",
            "python_version": "3.11.0",
            "lightgbm_version": "4.0.0",
            "numpy_version": "1.26.0",
            "pandas_version": "2.1.0",
            "timestamp_utc": "2026-11-23T00:00:00+00:00",
        }

        results = [
            LatencyResult(
                label="In-Process Plain Inference",
                iterations=100,
                latencies_ms=[3.0 + np.random.uniform(-0.5, 0.5) for _ in range(100)],
            ),
            LatencyResult(
                label="In-Process Explain Inference (TreeSHAP)",
                iterations=100,
                latencies_ms=[8.0 + np.random.uniform(-1.0, 1.0) for _ in range(100)],
            ),
        ]

        parity = {
            "status": "pass",
            "rows_checked": 100,
            "max_abs_diff": 1.2e-7,
            "violations": 0,
            "tolerance": 1e-6,
        }

        output_path = tmp_path / "reports" / "latency.md"
        generate_report(system_ctx, results, parity, output_path)

        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")

        # Verify structural elements
        assert "# SENTRIX Latency Benchmark Report" in content
        assert "## 1. System Context" in content
        assert "## 2. Latency Percentiles" in content
        assert "## 3. Score Parity Verification" in content
        assert "## 4. Optimization Ladder" in content
        assert "## 5. Methodology" in content
        assert "In-Process Plain Inference" in content
        assert "TreeSHAP" in content
        assert "✅ **PASS**" in content

    def test_report_budget_check_pass(self, tmp_path: Path) -> None:
        """Verify budget compliance is correctly indicated when p95 < 50 ms."""
        from scripts.benchmark import LatencyResult, generate_report

        ctx = dict.fromkeys(
            [
                "platform",
                "cpu",
                "cpu_count_logical",
                "cpu_count_physical",
                "ram_gb",
                "python_version",
                "lightgbm_version",
                "numpy_version",
                "pandas_version",
                "timestamp_utc",
            ],
            "test",
        )

        results = [
            LatencyResult(
                label="In-Process Plain Inference",
                iterations=100,
                latencies_ms=[5.0] * 100,
            ),
        ]

        parity = {
            "status": "pass",
            "rows_checked": 10,
            "max_abs_diff": 0.0,
            "violations": 0,
            "tolerance": 1e-6,
        }

        out = tmp_path / "latency.md"
        generate_report(ctx, results, parity, out)
        content = out.read_text(encoding="utf-8")

        assert "✅" in content
        assert "< 50 ms" in content

    def test_report_failed_parity(self, tmp_path: Path) -> None:
        """Verify report correctly reflects parity failures."""
        from scripts.benchmark import LatencyResult, generate_report

        ctx = dict.fromkeys(
            [
                "platform",
                "cpu",
                "cpu_count_logical",
                "cpu_count_physical",
                "ram_gb",
                "python_version",
                "lightgbm_version",
                "numpy_version",
                "pandas_version",
                "timestamp_utc",
            ],
            "test",
        )

        results = [
            LatencyResult(
                label="In-Process Plain Inference", iterations=10, latencies_ms=[5.0] * 10
            ),
        ]

        parity = {
            "status": "fail",
            "rows_checked": 100,
            "max_abs_diff": 5e-3,
            "violations": 12,
            "tolerance": 1e-6,
        }

        out = tmp_path / "latency.md"
        generate_report(ctx, results, parity, out)
        content = out.read_text(encoding="utf-8")

        assert "❌ **FAIL**" in content
        assert "12 violations" in content


class TestBenchmarkGating:
    """Test that benchmark exits gracefully when model artifacts are missing."""

    def test_missing_artifacts_returns_exit_code_2(self) -> None:
        """Verify benchmark returns exit code 2 when model is missing."""
        from scripts.benchmark import run_benchmark

        # With the CI fixture model, model_path won't exist at the production path
        # but settings might point to it. We patch to ensure non-existence.
        with patch("scripts.benchmark.settings") as mock_settings:
            mock_settings.STREAM_SAMPLE_PATH = Path("/nonexistent/stream.parquet")
            mock_settings.MODEL_PATH = Path("/nonexistent/model.txt")
            exit_code = run_benchmark(iterations=10, skip_http=True)
            assert exit_code == 2
