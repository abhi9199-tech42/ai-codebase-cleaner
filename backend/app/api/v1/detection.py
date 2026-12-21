"""Dead-code & dead-wait detection endpoints (PRD Sections 7 & 8)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.models.finding import Finding
from app.models.symbol import Symbol
from app.schemas.finding import FindingListOut
from app.services.detection_service import (
    detect_dead_code,
    detect_dead_waits,
    detect_micro_fixes,
)

router = APIRouter()


@router.get("/projects/{project_id}/findings", response_model=FindingListOut)
def list_findings(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    findings = (
        db.query(Finding).filter(Finding.project_id == project.id).all()
    )
    return {"findings": findings, "total": len(findings)}


@router.post("/projects/{project_id}/run")
def run_detection(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    symbols_by_file: dict[int, list[Symbol]] = {}
    for f in project.files:
        symbols_by_file[f.id] = f.symbols

    # Re-scans replace prior findings for this project (avoid duplicates).
    db.query(Finding).filter(Finding.project_id == project.id).delete(synchronize_session=False)
    db.commit()

    dead_code = detect_dead_code(db, project, symbols_by_file, project.local_path)
    dead_waits = detect_dead_waits(db, project, project.local_path)
    micro_fixes = detect_micro_fixes(db, project, project.local_path)
    return {
        "dead_code_findings": len(dead_code),
        "dead_wait_findings": len(dead_waits),
        "micro_fix_findings": len(micro_fixes),
        "total": len(dead_code) + len(dead_waits) + len(micro_fixes),
    }
