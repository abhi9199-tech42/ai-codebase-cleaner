"""Follow-up security requirements: leaked key, unowned projects, git, compose.

Covers:
* the previously leaked API key is gone from .env.example and rejected at startup
* unowned projects are denied instead of being accessible to any caller
* the unused check_project_team_access helper is removed
* git clone disables HTTP redirects
* docker-compose explicitly passes API_KEY to backend and worker services
"""

from __future__ import annotations

import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

import pytest

LEAKED_API_KEY = "xnCXCtx4" + "G6pSVHkVEMI2MJzA9PnlYg6b" + "-SxJ_m2fydo"
BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_leaked_api_key_is_removed_from_example_and_rejected(monkeypatch):
    from fastapi.testclient import TestClient
    from pydantic import ValidationError

    from app.core.config import Settings, is_rejected_api_key, settings
    from app.main import app

    example = (BACKEND_ROOT / ".env.example").read_text(encoding="utf-8")
    assert LEAKED_API_KEY not in example
    assert "API_KEY=" in example
    assert is_rejected_api_key(LEAKED_API_KEY) is True

    # Config load rejects the leaked value at startup.
    monkeypatch.setenv("API_KEY", LEAKED_API_KEY)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    # Lifespan also fails closed if the leaked value reaches the running app.
    monkeypatch.setattr(settings, "API_KEY", LEAKED_API_KEY)
    with pytest.raises(RuntimeError, match="leaked"):
        with TestClient(app):
            pass


def test_unowned_project_is_denied(client, make_project):
    from fastapi import HTTPException

    from app.api.deps import check_project_ownership
    from app.db.session import SessionLocal
    from app.models.project import Project

    db = SessionLocal()
    try:
        project = Project(
            name="unowned-project",
            source_type="local",
            status="analyzed",
            owner_api_key=None,
            team_id=None,
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        with pytest.raises(HTTPException) as exc:
            check_project_ownership(db, project.public_id, "any-api-key")
        assert exc.value.status_code == 403
        assert "no owner" in exc.value.detail.lower()
    finally:
        db.close()


def test_unused_check_project_team_access_helper_is_removed():
    from app.api import deps

    assert not hasattr(deps, "check_project_team_access")


def test_git_clone_disables_http_redirects(monkeypatch):
    from app.services import import_service

    captured: dict = {}

    def fake_clone(url, dest, **kwargs):
        captured["url"] = url
        captured["dest"] = dest
        captured["kwargs"] = kwargs

    monkeypatch.setattr(import_service.Repo, "clone_from", fake_clone)
    import_service._clone_repository("https://example.test/repo.git", "/tmp/dest")

    assert captured["url"] == "https://example.test/repo.git"
    assert captured["dest"] == "/tmp/dest"
    env = captured["kwargs"]["env"]
    assert env["GIT_CONFIG_COUNT"] == "1"
    assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
    assert env["GIT_CONFIG_VALUE_0"] == "false"


def test_docker_compose_passes_api_key_to_backend_and_worker():
    compose = (BACKEND_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    # Both services must receive API_KEY explicitly (not only via env_file).
    assert compose.count("API_KEY:") >= 2
    assert compose.count('${API_KEY:?API_KEY must be set}') >= 2
    backend_section = compose.split("  postgres:")[0]
    worker_section = compose.split("  worker:")[1].split("secrets:")[0]
    assert "API_KEY:" in backend_section
    assert "API_KEY:" in worker_section


@pytest.mark.skipif(shutil.which("git") is None, reason="git CLI not installed")
def test_git_clone_against_redirect_server_fails(tmp_path):
    """A real local HTTP server returning 302 must not be followed by clone."""
    from app.services import import_service

    hits: list[str] = []

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(302)
            self.send_header(
                "Location",
                f"http://127.0.0.1:{self.server.server_address[1]}/redirected/repo.git",
            )
            self.end_headers()

        def log_message(self, format, *args):  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/repo.git"
        with pytest.raises(Exception) as excinfo:
            import_service._clone_repository(url, str(tmp_path / "clone"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    error = str(excinfo.value)
    assert "302" in error or "redirect" in error.lower()
    assert hits and hits[0].startswith("/repo.git")
    assert not any("/redirected/" in hit for hit in hits)
