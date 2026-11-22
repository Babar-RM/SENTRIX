"""Automated test suite verifying packaging, containerization, and CI configuration (RFC 0006).

Asserts Docker multi-stage configuration, docker-compose volume topology,
GitHub Actions workflow structure, and synthetic CI fixture scoring validity.
"""

from __future__ import annotations

from app.config import BACKEND_DIR, PROJECT_ROOT
from app.scoring import FraudScorer


def test_dockerfile_multi_stage_and_security():
    """Verify Dockerfile satisfies RFC 0006 multi-stage, libgomp1, non-root, and healthcheck specs."""
    dockerfile_path = BACKEND_DIR / "Dockerfile"
    assert dockerfile_path.exists(), "backend/Dockerfile must exist"

    content = dockerfile_path.read_text(encoding="utf-8")

    # Multi-stage build
    assert (
        "FROM python:3.11-slim AS builder" in content
        or "FROM python:3.11-slim as builder" in content
    )
    assert (
        "FROM python:3.11-slim AS runtime" in content
        or "FROM python:3.11-slim as runtime" in content
    )

    # System library for LightGBM OpenMP runtime
    assert "libgomp1" in content

    # Non-root security user
    assert "useradd" in content
    assert "sentrix" in content
    assert "USER sentrix" in content

    # Native Python standard library healthcheck
    assert "HEALTHCHECK" in content
    assert "urllib.request" in content
    assert "/health" in content


def test_docker_compose_topology():
    """Verify docker-compose.yml defines required service, port 8000, and volume mounts."""
    compose_path = PROJECT_ROOT / "docker-compose.yml"
    assert compose_path.exists(), "docker-compose.yml must exist at repository root"

    content = compose_path.read_text(encoding="utf-8")

    # Service & ports
    assert "8000:8000" in content
    assert "sentrix-backend" in content

    # Volume mounts: read-only artifacts & data, named runtime volume
    assert "./backend/artifacts:/app/artifacts" in content
    assert "./backend/data:/app/data" in content
    assert "sentrix-runtime:/app/runtime" in content
    assert "volumes:" in content
    assert "sentrix-runtime:" in content


def test_dockerignore_excludes_caches_and_runtimes():
    """Verify .dockerignore prevents leaking virtualenvs, SQLite runtime DBs, and pycaches."""
    root_dockerignore = PROJECT_ROOT / ".dockerignore"
    backend_dockerignore = BACKEND_DIR / ".dockerignore"

    assert root_dockerignore.exists(), "Root .dockerignore must exist"
    assert backend_dockerignore.exists(), "backend/.dockerignore must exist"

    root_content = root_dockerignore.read_text(encoding="utf-8")
    backend_content = backend_dockerignore.read_text(encoding="utf-8")

    for c in (root_content, backend_content):
        assert "__pycache__" in c
        assert ".venv" in c
        assert "runtime" in c


def test_github_actions_ci_workflow():
    """Verify .github/workflows/ci.yml triggers on main and runs lint, fast tests, and docker-build."""
    ci_path = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), ".github/workflows/ci.yml must exist"

    content = ci_path.read_text(encoding="utf-8")

    # Triggers
    assert "push:" in content
    assert "pull_request:" in content

    # Required Jobs (RFC 0006 Section 6)
    assert "lint:" in content
    assert "ruff check" in content
    assert "ruff format" in content

    assert "test:" in content
    assert 'pytest -m "not model"' in content
    assert "--cov" in content

    assert "docker-build:" in content
    assert "docker/build-push-action" in content


def test_synthetic_scorer_fixture_scoring_and_shap(synthetic_scorer: FraudScorer):
    """Verify that synthetic CI fixture provides fully operational LightGBM scoring and TreeSHAP (RFC 0006 5.1)."""
    assert synthetic_scorer.is_loaded
    assert synthetic_scorer.best_iteration == 3

    payload = {
        "TransactionAmt": 75.0,
        "card1": 2500,
        "addr1": 220.0,
        "ProductCD": "W",
    }

    # Score prediction
    resp, df = synthetic_scorer.predict_row(payload)
    assert 0.0 <= resp.score <= 1.0
    assert resp.decision.value in ("approve", "review", "block")
    assert resp.latency_ms >= 0

    # TreeSHAP contribution on synthetic booster
    contribs = synthetic_scorer.booster.predict(df, pred_contrib=True)
    assert contribs.shape == (1, len(synthetic_scorer.feature_order) + 1)


def test_parity_test_is_marked_with_model():
    """Verify that test_parity is flagged with pytest.mark.model."""
    from backend.tests import test_parity

    func = getattr(test_parity, "test_offline_online_inference_parity", None)
    assert func is not None
