"""Project import and read endpoints (PRD Section 3 / BUILD_PLAN Phase 1)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.models.project import Project
from app.schemas.project import (
    ProjectImportRequest,
    ProjectImportResponse,
    ProjectListOut,
    ProjectOut,
)
from app.services.import_service import import_project

router = APIRouter()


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
