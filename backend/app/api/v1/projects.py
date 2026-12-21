"""Project import and read endpoints (PRD Section 3 / BUILD_PLAN Phase 1)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, check_team_access, get_db
from app.models.project import Project
from app.schemas.project import (
    ProjectImportRequest,
    ProjectImportResponse,
    ProjectListOut,
    ProjectOut,
)
from app.services.import_service import import_project

router = APIRouter()

_KNOWN_EDITORS = [
    {"id": "code", "name": "VS Code", "cmd": "code"},
    {"id": "cursor", "name": "Cursor", "cmd": "cursor"},
    {"id": "antigravity", "name": "Antigravity", "cmd": "antigravity"},
    {"id": "agy", "name": "Antigravity CLI", "cmd": "agy"},
    {"id": "windsurf", "name": "Windsurf", "cmd": "windsurf"},
    {"id": "zed", "name": "Zed", "cmd": "zed"},
    {"id": "subl", "name": "Sublime Text", "cmd": "subl"},
    {"id": "gedit", "name": "GEdit", "cmd": "gedit"},
    {"id": "mousepad", "name": "Mousepad", "cmd": "mousepad"},
    {"id": "xdg-open", "name": "System Default", "cmd": "xdg-open"},
]


@router.get("/editors")
def list_installed_editors(api_key: ApiKey):
    import shutil

    available = [
        {"id": e["id"], "name": e["name"]}
        for e in _KNOWN_EDITORS
        if shutil.which(e["cmd"])
    ]
    return {"editors": available}


@router.post("/open-in-editor")
def open_file_in_editor(
    payload: dict,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    import shutil
    import subprocess
    from pathlib import Path as FsPath

    project_id = payload.get("project_id")
    rel_path = payload.get("path")
    editor_id = payload.get("editor_id")
    if not project_id or not rel_path or not editor_id:
        raise HTTPException(status_code=400, detail="project_id, path, and editor_id are required")

    editor = next((e for e in _KNOWN_EDITORS if e["id"] == editor_id), None)
    if not editor or not shutil.which(editor["cmd"]):
        raise HTTPException(status_code=400, detail=f"Editor '{editor_id}' is not installed")

    project = check_project_ownership(db, UUID(str(project_id)), api_key)
    root = FsPath(project.local_path or "").resolve()
    target = (root / str(rel_path)).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found in project")

    subprocess.Popen(
        [editor["cmd"], str(target)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return {"opened": True, "editor": editor["name"], "path": str(target)}


@router.post("/import", response_model=ProjectImportResponse, status_code=202)
def import_project_endpoint(
    request: ProjectImportRequest,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    """Import a Git/GitHub URL or local path.

    Runs the Phase 1 pipeline: scan -> framework detection -> dependency
    extraction -> AST parse -> graph -> immutable baseline snapshot.
    Original source is never modified.
    """
    # PRD Section 18: if a team is specified, the caller must be a member.
    team_id = None
    organization_id = None
    if request.team_id is not None:
        from app.models.team import Team

        team = db.query(Team).filter(Team.id == request.team_id).first()
        if team is None:
            raise HTTPException(status_code=404, detail="Team not found")
        check_team_access(db, request.team_id, api_key)
        team_id = team.id
        organization_id = team.organization_id

    try:
        result = import_project(
            source_type=request.source_type,
            source_url=request.source_url,
            name=request.name,
            zip_file_path=request.zip_file_path,
            local_path=request.local_path,
            db=db,
            owner_api_key=api_key,
            team_id=team_id,
            organization_id=organization_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Import failed")
        raise HTTPException(status_code=500, detail="Import failed")
    return result


@router.get("/", response_model=ProjectListOut)
def list_projects(
    api_key: ApiKey,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    offset = (page - 1) * page_size
    query = db.query(Project).filter(Project.owner_api_key == api_key)
    total = query.count()
    projects = (
        query.order_by(Project.created_at.desc(), Project.id.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return {"projects": projects, "total": total}


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    return project


@router.get("/{project_id}/files")
def list_files(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    return {"files": project.files, "total": len(project.files)}


@router.get("/{project_id}/symbols")
def list_symbols(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    symbols = []
    for f in project.files:
        symbols.extend(f.symbols)
    return {"symbols": symbols, "total": len(symbols)}


@router.get("/{project_id}/file-content")
def get_file_content(
    project_id: UUID,
    api_key: ApiKey,
    path: str | None = None,
    file_id: int | None = None,
    db: Session = Depends(get_db),
):
    from pathlib import Path as FsPath

    project = check_project_ownership(db, project_id, api_key)
    if file_id is not None and not path:
        match = next((f for f in project.files if f.id == file_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="File ID not found in project")
        path = match.path
    if not path:
        raise HTTPException(status_code=400, detail="path or file_id is required")

    root = FsPath(project.local_path or "").resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found in project")
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {exc}")
    return {"path": path, "full_path": str(target), "content": content}
