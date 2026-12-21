"""Pytest configuration for the AI Codebase Cleaner backend.

A disposable SQLite database and isolated storage directories are configured
BEFORE importing the FastAPI app so tests never touch the dev database.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_TMP_ROOT = tempfile.mkdtemp(prefix="ai-codebase-cleaner-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_ROOT}/test.db"
os.environ["PROJECTS_STORAGE_DIR"] = f"{_TMP_ROOT}/projects"
os.environ["SNAPSHOTS_DIR"] = f"{_TMP_ROOT}/snapshots"
os.environ["WORKTREES_DIR"] = f"{_TMP_ROOT}/worktrees"
os.environ["IMPORT_ROOT"] = "/tmp"
# API key for auth on /api/v1 data/state routes (router.py requires it).
os.environ["API_KEY"] = "xnCXCtx4G6pSVHkVEMI2MJzA9PnlYg6b-SxJ_m2fydo"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    _API_KEY = os.environ.get("API_KEY", "xnCXCtx4G6pSVHkVEMI2MJzA9PnlYg6b-SxJ_m2fydo")
    with TestClient(app, headers={"X-API-Key": _API_KEY}) as test_client:
        yield test_client


@pytest.fixture
def make_project(tmp_path):
    """Factory: create a sample project tree from {relative_path: content}."""

    def _make(files: dict[str, str], name: str = "sample-project") -> Path:
        root = tmp_path / name
        root.mkdir(parents=True, exist_ok=True)
        for rel_path, content in files.items():
            target = root / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return root

    return _make


def import_local(client: TestClient, project_dir: Path, name: str | None = None) -> dict:
    response = client.post(
        "/api/v1/projects/import",
        json={
            "source_type": "local",
            "name": name or project_dir.name,
            "local_path": str(project_dir),
        },
    )
    assert response.status_code == 202, response.text
    return response.json()
