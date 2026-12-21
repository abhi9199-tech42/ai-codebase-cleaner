"""Security hardening tests: required API key, ownership 403, and SSRF DNS checks."""

from __future__ import annotations

import socket
from uuid import UUID

import pytest


def test_api_key_is_required_and_startup_fails_when_unset(monkeypatch):
    from fastapi.testclient import TestClient
    from pydantic import ValidationError

    from app.core.config import Settings, settings
    from app.main import app

    # No default value: the field is required.
    assert Settings.model_fields["API_KEY"].is_required()

    # Unset API_KEY (and no .env file) fails validation at startup/config load.
    monkeypatch.delenv("API_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    # Blank API_KEY is rejected too.
    monkeypatch.setenv("API_KEY", "   ")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    # Application lifespan fails closed if the key is empty at startup.
    monkeypatch.setattr(settings, "API_KEY", "")
    with pytest.raises(RuntimeError, match="API_KEY"):
        with TestClient(app):
            pass


def test_check_project_ownership_denies_non_owner_without_team(client, make_project):
    from fastapi import HTTPException

    from app.api.deps import check_project_ownership
    from app.db.session import SessionLocal
    from app.models.organization import Organization
    from app.models.project import Project
    from app.models.team import Team, TeamMembership

    from conftest import import_local

    root = make_project(
        {"app/__init__.py": "", "app/main.py": "x = 1\n"},
        name="ownership-demo",
    )
    body = import_local(client, root, name="ownership-demo")
    project_uuid = UUID(body["project_id"])

    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.public_id == project_uuid).first()
        assert project is not None
        assert project.owner_api_key is not None

        # Non-owner without a team gets 403 (previously fell through as allowed).
        with pytest.raises(HTTPException) as exc:
            check_project_ownership(db, project_uuid, "different-api-key")
        assert exc.value.status_code == 403

        # Team members keep access; outsiders to the team are still denied.
        org = Organization(name="Ownership Org", slug="ownership-org-test")
        db.add(org)
        db.flush()
        team = Team(
            organization_id=org.id,
            name="Ownership Team",
            slug="ownership-team-test",
        )
        db.add(team)
        db.flush()
        db.add(TeamMembership(team_id=team.id, api_key="team-member-key", role="member"))
        project.team_id = team.id
        project.organization_id = org.id
        db.commit()

        allowed = check_project_ownership(db, project_uuid, "team-member-key")
        assert allowed.id == project.id

        with pytest.raises(HTTPException) as exc_team:
            check_project_ownership(db, project_uuid, "outsider-key")
        assert exc_team.value.status_code == 403
    finally:
        db.close()


def test_source_url_hostname_is_resolved_and_private_ip_rejected(monkeypatch):
    from app.services import import_service

    resolved_hosts: list[str] = []

    def private_getaddrinfo(host, port, *args, **kwargs):
        resolved_hosts.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0))]

    monkeypatch.setattr(import_service.socket, "getaddrinfo", private_getaddrinfo)
    with pytest.raises(ValueError, match="private/loopback/link-local"):
        import_service._validate_source_url("https://internal.example.test/repo.git")
    assert resolved_hosts == ["internal.example.test"]

    # A hostname resolving to a public address is still accepted.
    def public_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(import_service.socket, "getaddrinfo", public_getaddrinfo)
    url = "https://public.example.test/repo.git"
    assert import_service._validate_source_url(url) == url

    # Literal private IPs remain rejected without DNS.
    with pytest.raises(ValueError, match="private/loopback/link-local"):
        import_service._validate_source_url("http://127.0.0.1/repo.git")
