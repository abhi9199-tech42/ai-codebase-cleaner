"""Project import orchestrator (PRD Section 3 / BUILD_PLAN Phase 1).

Supports Git/GitHub URL, ZIP upload, and local project upload. The original
project source is copied/cloned into an isolated storage directory and only
read — never modified. GitHub is handled via the generic Git URL path (token
auth can be added to the clone URL when required).
"""

from __future__ import annotations

import ipaddress
import os
import socket
import shutil
import uuid
import zipfile
from typing import Optional
from urllib.parse import urlparse

from git import Repo  # GitPython
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.file import File
from app.models.project import Project
from app.models.symbol import Symbol
from app.services.dependency_extractor import extract_dependencies
from app.services.framework_detector import detect_framework
from app.services.graph_service import build_graph
from app.services.parser import ParseResult, parse_source
from app.services.scanner import CODE_LANGUAGES, scan_project
from app.services.snapshot_service import create_snapshot


def _storage_dir() -> str:
    os.makedirs(settings.PROJECTS_STORAGE_DIR, exist_ok=True)
    # Absolute paths so sandboxes / subprocesses with a different cwd resolve it.
    return os.path.abspath(settings.PROJECTS_STORAGE_DIR)


def _import_root() -> str:
    """Operator-configured import root. All local_path/zip_file_path imports
    must resolve inside this directory after canonicalization."""
    root = settings.IMPORT_ROOT or "./data"
    os.makedirs(root, exist_ok=True)
    return os.path.abspath(root)


def _validate_path_within_root(path: str, label: str) -> str:
    """Canonicalize a caller-supplied path and ensure it resolves inside the
    import root. Rejects '..' basenames, '/etc'-style escapes, and any path
    outside the import root."""
    if not path:
        raise ValueError(f"{label} is required")
    # Reject obvious traversal basenames before canonicalization.
    base = os.path.basename(path.rstrip("/"))
    if base in (".", ".."):
        raise ValueError(f"{label} must not resolve to '.' or '..': {path!r}")
    real = os.path.realpath(path)
    root = _import_root()
    # Ensure the real path is inside the import root.
    if not (real == root or real.startswith(root + os.sep)):
        raise ValueError(
            f"{label} resolves outside the import root {root}: {path!r} -> {real!r}"
        )
    return real


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _resolve_host_addresses(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Parse an IP literal or resolve a hostname to all its addresses (fail closed)."""
    try:
        return [ipaddress.ip_address(host)]
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, OSError) as exc:
        raise ValueError(f"source_url host {host!r} could not be resolved") from exc
    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for info in infos:
        sockaddr = info[4] if len(info) > 4 else None
        if not sockaddr:
            continue
        try:
            addresses.append(ipaddress.ip_address(sockaddr[0]))
        except ValueError:
            continue
    if not addresses:
        raise ValueError(f"source_url host {host!r} could not be resolved")
    return addresses


def _git_clone_env() -> dict[str, str]:
    """Environment for clone subprocesses: never follow HTTP redirects (SSRF)."""
    env = dict(os.environ)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "http.followRedirects"
    env["GIT_CONFIG_VALUE_0"] = "false"
    return env


def _clone_repository(source_url: str, project_dir: str) -> None:
    Repo.clone_from(source_url, project_dir, env=_git_clone_env())


def _validate_source_url(source_url: str) -> str:
    """Restrict git source URLs to allow-listed http/https hosts. Rejects
    file://, ext://, and private/loopback/link-local addresses (SSRF).

    Bare local paths (no scheme) are validated as import-root paths instead.
    """
    if not source_url:
        raise ValueError("source_url is required")
    parsed = urlparse(source_url)
    scheme = (parsed.scheme or "").lower()

    # Explicitly reject file:// and ext:// transports.
    if scheme in ("file", "ext"):
        raise ValueError(f"source_url scheme {scheme}:// is not allowed")

    # Bare local path (no scheme) — validate as an import-root path.
    if not scheme:
        return _validate_path_within_root(source_url, "source_url")

    # http/https URLs — validate host is not private/loopback/link-local.
    if scheme not in ("http", "https"):
        raise ValueError(f"source_url scheme must be http or https, got {scheme!r}")
    host = parsed.hostname or ""
    if not host:
        raise ValueError("source_url must include a hostname")
    # Reject private / loopback / link-local addresses (SSRF to internal services).
    # Hostnames are resolved first so a public name pointing at a private IP is
    # rejected before any clone attempt.
    addresses = _resolve_host_addresses(host)
    if any(_is_blocked_ip(addr) for addr in addresses):
        raise ValueError(
            f"source_url host {host} resolves to a private/loopback/link-local address"
        )
    return source_url


def import_project(
    source_type: str,
    source_url: Optional[str] = None,
    name: Optional[str] = None,
    zip_file_path: Optional[str] = None,
    local_path: Optional[str] = None,
    db: Session = None,
    owner_api_key: Optional[str] = None,
    team_id: Optional[int] = None,
    organization_id: Optional[int] = None,
) -> dict:
    """Import a project and run the Phase 1 analysis pipeline."""
    own_db = db is None
    if own_db:
        db = SessionLocal()
    try:
        return _import_project_tx(
            db,
            source_type=source_type,
            source_url=source_url,
            name=name,
            zip_file_path=zip_file_path,
            local_path=local_path,
            owner_api_key=owner_api_key,
            team_id=team_id,
            organization_id=organization_id,
        )
    finally:
        if own_db:
            db.close()


def _import_project_tx(
    db,
    source_type,
    source_url,
    name,
    zip_file_path,
    local_path,
    owner_api_key=None,
    team_id=None,
    organization_id=None,
) -> dict:
    project_name = name or source_url or local_path or "imported-project"
    safe_name = (
        "".join(c if c.isalnum() or c in "-_" else "-" for c in project_name)
        .strip("-")
        or "project"
    )
    project_dir = os.path.join(_storage_dir(), f"{safe_name}-{uuid.uuid4().hex[:8]}")
    os.makedirs(project_dir, exist_ok=True)

    # ---- Stage 1: acquire source into an isolated working copy ----
    if source_type in ("git", "github") and source_url:
        source_url = _validate_source_url(source_url)
        _clone_repository(source_url, project_dir)
    elif source_type == "zip" and zip_file_path and os.path.isfile(zip_file_path):
        zip_file_path = _validate_path_within_root(zip_file_path, "zip_file_path")
        with zipfile.ZipFile(zip_file_path, "r") as zf:
            zf.extractall(project_dir)
    elif source_type == "local" and local_path and os.path.isdir(local_path):
        local_path = _validate_path_within_root(local_path, "local_path")
        target = os.path.join(project_dir, os.path.basename(local_path.rstrip("/")))
        if os.path.exists(target):
            shutil.rmtree(target)
        shutil.copytree(local_path, target)
        project_dir = target
    else:
        raise ValueError(f"Unsupported import source or missing source: {source_type}")

    # ---- Stage 2: scan files ----
    scanned = scan_project(
        project_dir,
        max_file_size_mb=settings.MAX_FILE_SIZE_MB,
        max_files=settings.MAX_IMPORTED_FILES,
    )
    code_files = [sf for sf in scanned if sf.language in CODE_LANGUAGES]

    # ---- Stage 3: framework detection (Python files only) ----
    python_files = [sf for sf in scanned if sf.is_python]
    source_pairs = []
    for sf in python_files:
        try:
            with open(sf.abs_path, "r", encoding="utf-8", errors="replace") as f:
                source = f.read()
        except OSError:
            source = ""
        source_pairs.append((sf.path, source))
    fw_result = detect_framework(source_pairs)

    # ---- Stage 4: dependency extraction ----
    dep_result = extract_dependencies(project_dir)

    # ---- Stage 5: create project record ----
    project = Project(
        name=project_name,
        source_type=source_type,
        source_url=source_url,
        local_path=project_dir,
        framework=fw_result.framework,
        status="analyzing",
        total_files=len(scanned),
        owner_api_key=owner_api_key,
        team_id=team_id,
        organization_id=organization_id,
    )
    db.add(project)
    db.flush()

    # ---- Stage 6: persist files + parse symbols ----
    file_orm_map: dict[str, File] = {}
    symbols_by_file: dict[int, list[Symbol]] = {}
    import_map: dict[int, list[str]] = {}
    total_symbols = 0

    for sf in scanned:
        orm_file = File(
            project_id=project.id,
            path=sf.path,
            language=sf.language,
            size_bytes=sf.size_bytes,
            sha256=sf.sha256,
            is_python=sf.is_python,
            is_entry_point=sf.is_entry_point,
            parsed=False,
            framework_hints="[]",
        )
        db.add(orm_file)
        db.flush()
        file_orm_map[sf.path] = orm_file

        if sf.language in CODE_LANGUAGES:
            source = ""
            try:
                with open(sf.abs_path, "r", encoding="utf-8", errors="replace") as f:
                    source = f.read()
            except OSError:
                pass
            parse_result: ParseResult = parse_source(source, sf.path, sf.language)
            orm_file.parsed = parse_result.parsed
            orm_file.parse_error = parse_result.parse_error
            if parse_result.parse_error:
                orm_file.framework_hints = f'["parse_error:{parse_result.parse_error}"]'
            db.add(orm_file)

            remaining = settings.MAX_SYMBOLS_PER_PROJECT - total_symbols
            if remaining > 0:
                orm_symbols: list[Symbol] = []
                for sym in parse_result.symbols:
                    if total_symbols >= settings.MAX_SYMBOLS_PER_PROJECT:
                        break
                    orm_sym = Symbol(
                        file_id=orm_file.id,
                        symbol_type=sym.symbol_type,
                        name=sym.name,
                        qualified_name=sym.qualified_name,
                        line_start=sym.line_start,
                        line_end=sym.line_end,
                        docstring=sym.docstring,
                        cyclomatic_complexity=sym.cyclomatic_complexity,
                        is_async=sym.is_async,
                        is_api_endpoint=sym.is_api_endpoint,
                        http_method=sym.http_method,
                        route_path=sym.route_path,
                        decorators=sym.decorators,
                        returns_annotation=sym.returns_annotation,
                    )
                    db.add(orm_sym)
                    db.flush()
                    orm_symbols.append(orm_sym)
                    total_symbols += 1
                symbols_by_file[orm_file.id] = orm_symbols
            import_map[orm_file.id] = parse_result.imports

    db.flush()

    # ---- Stage 7: build graph ----
    build_graph(
        db,
        project,
        list(file_orm_map.values()),
        symbols_by_file,
        import_map,
        max_nodes=settings.MAX_GRAPH_NODES,
        max_edges=settings.MAX_GRAPH_EDGES,
    )

    # ---- Stage 8: immutable baseline snapshot ----
    analysis_metadata = {
        "framework": fw_result.framework,
        "framework_confidence": fw_result.confidence,
        "files_scanned": len(scanned),
        "python_files": len(python_files),
        "framework_hints": fw_result.hints,
        "parser": "ast",
    }
    create_snapshot(
        db,
        project,
        scanned,
        commit_hash=None,
        dependency_info={
            "requirements_txt": dep_result.requirements_txt,
            "setup_py": dep_result.setup_py,
            "pyproject_toml": dep_result.pyproject_toml,
            "pipfile": dep_result.pipfile,
            "all": dep_result.all_dependencies,
            "files_found": dep_result.files_found,
        },
        analysis_metadata=analysis_metadata,
    )

    # ---- Stage 9: finalize project ----
    project.framework = fw_result.framework
    project.status = "analyzed"
    project.total_files = len(scanned)
    project.total_functions = sum(
        1
        for syms in symbols_by_file.values()
        for s in syms
        if s.symbol_type in ("function", "method", "api_endpoint")
    )
    project.total_endpoints = sum(
        1 for syms in symbols_by_file.values() for s in syms if s.symbol_type == "api_endpoint"
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    return {
        "project_id": str(project.public_id),
        "name": project.name,
        "source_type": project.source_type,
        "framework": project.framework,
        "status": project.status,
        "total_files": project.total_files,
        "total_functions": project.total_functions,
        "total_endpoints": project.total_endpoints,
        "local_path": project.local_path,
        "baseline_snapshot_id": project.baseline_snapshot_id,
        "message": (
            "Project imported and analyzed (Phase 1 complete). "
            "Original source untouched."
        ),
    }
