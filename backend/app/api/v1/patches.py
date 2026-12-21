"""Patch / modification endpoints (PRD Sections 6, 9; Phase 3)."""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.models.finding import Finding
from app.models.patch import Patch
from app.models.project import Project
from app.schemas.patch import PatchListOut, PatchOut
from app.services.transformation_engine import generate_patch_proposal

router = APIRouter()


@router.get("/", response_model=PatchListOut)
def list_patches(
    project_id: Optional[UUID] = None,
    api_key: ApiKey = None,
    db: Session = Depends(get_db),
):
    query = db.query(Patch).join(Project, Patch.project_id == Project.id).filter(
        Project.owner_api_key == api_key
    )
    if project_id is not None:
        project = db.query(Project).filter(Project.public_id == project_id).first()
        if project is None:
            return {"patches": [], "total": 0}
        if project.owner_api_key is not None and project.owner_api_key != api_key:
            raise HTTPException(status_code=403, detail="Not authorized to access this project")
        query = query.filter(Patch.project_id == project.id)
    patches = query.order_by(Patch.created_at.desc()).all()
    return {"patches": patches, "total": len(patches)}


@router.get("/{patch_id}", response_model=PatchOut)
def get_patch(
    patch_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    patch = (
        db.query(Patch)
        .join(Project, Patch.project_id == Project.id)
        .filter(Patch.public_id == patch_id, Project.owner_api_key == api_key)
        .first()
    )
    if patch is None:
        raise HTTPException(status_code=404, detail="Patch not found")
    return patch


def _resolve_finding(db: Session, project: Project, raw: str) -> Finding:
    """Resolve a finding by internal id or public UUID."""
    finding: Optional[Finding] = None
    if raw.isdigit():
        finding = (
            db.query(Finding)
            .filter(Finding.id == int(raw), Finding.project_id == project.id)
            .first()
        )
    if finding is None:
        try:
            finding = (
                db.query(Finding)
                .filter(Finding.public_id == UUID(raw), Finding.project_id == project.id)
                .first()
            )
        except (ValueError, AttributeError):
            finding = None
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found in project")
    return finding


@router.post("/", response_model=PatchOut, status_code=202)
def create_patch(
    project_id: UUID,
    mode: str = "A",
    description: Optional[str] = None,
    finding_id: Optional[str] = None,
    file_id: Optional[str] = None,
    api_key: ApiKey = None,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    if mode not in ("A", "B"):
        raise HTTPException(status_code=400, detail="mode must be A or B")

    finding = _resolve_finding(db, project, finding_id) if finding_id else None

    parsed_file_id: Optional[int] = None
    if file_id:
        if str(file_id).isdigit():
            parsed_file_id = int(str(file_id))
        else:
            raise HTTPException(status_code=400, detail="file_id must be an integer id")

    try:
        proposal = generate_patch_proposal(
            db,
            project,
            mode=mode,
            finding=finding,
            file_id=parsed_file_id,
            description=description or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    patch = Patch(
        project_id=project.id,
        finding_id=finding.id if finding is not None else None,
        mode=proposal.mode,
        description=proposal.description,
        original_implementation=proposal.original_implementation,
        proposed_implementation=proposal.proposed_implementation,
        diff=proposal.diff,
        changes=[c.to_dict() for c in proposal.changes],
        affected_components=proposal.affected_components,
        risk_factors=proposal.risk_factors,
        impact_report=proposal.impact_report,
        risk_score=proposal.risk_score,
        risk_classification=proposal.risk_classification,
        approval_required=proposal.approval_required,
        status="pending",
        characterization_tests=proposal.characterization_tests,
        owner_api_key=api_key,
    )
    db.add(patch)
    db.commit()
    db.refresh(patch)
    return patch
