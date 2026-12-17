"""Tests for Pegas Docker Compose configuration and .env-free startup."""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]

EXPECTED_ENV_VARS = {
    "GOOGLE_API_KEY",
    "GOOGLE_GENAI_USE_ENTERPRISE",
    "ADK_MODEL",
    "ADK_THINKING_LEVEL",
    "LIVE_MODEL",
    "LIVE_THINKING_LEVEL",
    "LIVE_VOICE",
    "QDRANT_URL",
    "QDRANT_COLLECTION",
    "EMBEDDING_MODEL",
    "HOST",
    "PORT",
}


def test_compose_pegas_services_and_env_contract():
    data = yaml.safe_load(
        (ROOT_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    )
    services = data["services"]

    assert "qdrant" in services
    assert "healthcheck" in services["qdrant"]

    ingest = services["pegas_ingest"]
    agent = services["pegas_agent"]

    for service in (ingest, agent):
        assert "env_file" not in service
        assert service["build"]["dockerfile"] == "Dockerfile.pegas"
        env = service["environment"]
        assert set(env.keys()) == EXPECTED_ENV_VARS
        assert env["GOOGLE_API_KEY"].startswith("${GOOGLE_API_KEY:?")
        assert env["ADK_MODEL"] == "${ADK_MODEL:-gemini-3.8-flash}"
        assert env["QDRANT_URL"] == "${QDRANT_URL:-http://qdrant:6333}"
        assert env["HOST"] == "${HOST:-0.0.0.0}"
        assert env["PORT"] == "${PORT:-8001}"

    assert ingest["command"] == ["python", "-m", "pegas_agent.knowledge.ingest"]
    assert ingest["restart"] == "no"
    assert ingest["depends_on"] == {"qdrant": {"condition": "service_healthy"}}

    assert agent["depends_on"] == {
        "qdrant": {"condition": "service_healthy"},
        "pegas_ingest": {"condition": "service_completed_successfully"},
    }
    assert "${PORT:-8001}:${PORT:-8001}" in agent["ports"]
    assert "healthcheck" in agent


def test_dockerfile_and_dockerignore_exclude_dotenv():
    dockerignore_lines = {
        line.strip()
        for line in (ROOT_DIR / ".dockerignore")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert ".env" in dockerignore_lines
    assert "**/.env" in dockerignore_lines

    dockerfile = (ROOT_DIR / "Dockerfile.pegas").read_text(encoding="utf-8")
    assert "uv sync --frozen --no-dev" in dockerfile
    assert "COPY main_pegas.py" in dockerfile
    assert "COPY pegas_agent" in dockerfile
    assert "COPY static_pegas" in dockerfile
    assert "USER appuser" in dockerfile
    assert 'CMD ["python", "main_pegas.py"]' in dockerfile


def test_entrypoints_do_not_load_dotenv():
    for filename in ("main_pegas.py", "main_text.py"):
        source = (ROOT_DIR / filename).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "dotenv" not in alias.name
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module and "dotenv" in node.module)
            elif isinstance(node, ast.Name):
                assert node.id != "load_dotenv"
