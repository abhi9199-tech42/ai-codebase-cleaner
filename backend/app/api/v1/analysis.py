"""Analysis endpoints: re-run Phase 1 pipeline, snapshot, integrity verify."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.models.project import Project
from app.models.snapshot import Snapshot
from app.services.import_service import import_project
from app.services.snapshot_service import verify_snapshot_integrity
from app.services.scanner import scan_project

router = APIRouter()


@router.post("/projects/{project_id}/reanalyze")
def reanalyze(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    if not project.local_path:
        raise HTTPException(status_code=400, detail="No local path for project")
    result = import_project(
        source_type=project.source_type,
        source_url=project.source_url,
        name=project.name,
        local_path=project.local_path,
        db=db,
        owner_api_key=api_key,
    )
    return result


@router.post("/projects/{project_id}/reanalyze-incremental")
def reanalyze_incremental(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    """Re-analyze only files that changed since the last snapshot (Phase 5).

    Compares on-disk SHA-256 hashes against the baseline snapshot, re-parses
    changed/new files, removes deleted files, and rebuilds the graph.
    Original source is never modified.
    """
    project = check_project_ownership(db, project_id, api_key)
    if not project.local_path:
        raise HTTPException(status_code=400, detail="No local path for project")
    try:
        from app.services.incremental_service import incremental_reanalyze

        return incremental_reanalyze(db, project, project.local_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Incremental re-analysis failed")
        raise HTTPException(status_code=500, detail="Incremental re-analysis failed")


@router.get("/projects/{project_id}/snapshot")
def get_snapshot(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    if project.baseline_snapshot_id is None:
        raise HTTPException(status_code=404, detail="No baseline snapshot")
    snapshot = (
        db.query(Snapshot).filter(Snapshot.id == project.baseline_snapshot_id).first()
    )
    return snapshot


@router.post("/projects/{project_id}/snapshot/verify")
def verify_snapshot(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    if not project.local_path:
        raise HTTPException(status_code=400, detail="No local path for project")
    scanned = scan_project(project.local_path)
    intact = verify_snapshot_integrity(db, project, scanned)
    return {"intact": intact, "project_id": str(project_id)}
