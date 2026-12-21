"""Validation pipeline endpoints (PRD Section 10, 12 steps, gVisor sandbox)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.models.patch import Patch
from app.services.validation_service import run_validation_pipeline

router = APIRouter()


@router.post("/run/{project_id}/{patch_id}")
def run_validation(
    project_id: UUID,
    patch_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    from app.models.project import Project

    project = check_project_ownership(db, project_id, api_key)
    patch = (
        db.query(Patch)
        .filter(Patch.public_id == patch_id, Patch.project_id == project.id)
        .first()
    )
    if patch is None:
        raise HTTPException(status_code=404, detail="Patch not found for project")

    if patch.status == "rejected":
        raise HTTPException(
            status_code=409,
            detail="Patch was rejected by a developer and cannot be validated/applied.",
        )

    report = run_validation_pipeline(db, project, patch)
    return {
        "project_id": report.project_id,
        "patch_id": report.patch_id,
        "overall_passed": report.overall_passed,
        "runtime": report.runtime,
        "isolated": report.isolated,
        "platform": report.platform,
        "duration_ms": report.duration_ms,
        "applied_in_sandbox": report.applied_in_sandbox,
        "steps": [
            {
                "name": s.name,
                "passed": s.passed,
                "detail": s.detail,
                "mandatory": s.mandatory,
            }
            for s in report.steps
        ],
        "baseline_tests": report.baseline_tests,
        "patched_tests": report.patched_tests,
        "behavior_comparison": report.behavior_comparison,
        "report": report.report,
    }
