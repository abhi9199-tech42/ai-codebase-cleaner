"""Developer approval workflow endpoint (PRD Section 13)."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, get_db
from app.models.approval import Approval
from app.models.patch import Patch
from app.models.project import Project
from app.schemas.approval import ApprovalOut, ApprovalRequest

router = APIRouter()


@router.post("/{patch_id}", response_model=ApprovalOut)
def record_approval(
    patch_id: UUID,
    request: ApprovalRequest,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    patch = db.query(Patch).filter(Patch.public_id == patch_id).first()
    if patch is None:
        raise HTTPException(status_code=404, detail="Patch not found")

    # Authorization: the caller must own the project that the patch belongs to.
    project = (
        db.query(Project)
        .filter(Project.id == patch.project_id, Project.owner_api_key == api_key)
        .first()
    )
    if project is None:
        raise HTTPException(
            status_code=403, detail="Not authorized to approve patches for this project"
        )

    if request.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision must be approved or rejected")

    # decided_by comes from the authenticated principal, not the request body,
    # so a caller cannot forge approvals attributed to another developer.
    decided_by = api_key

    approval = Approval(
        patch_id=patch.id,
        decision=request.decision,
        decided_by=decided_by,
        comments=request.comments,
    )
    if request.decision == "rejected":
        patch.status = "rejected"
        patch.approved_by = None
        patch.approved_at = None
    elif patch.status == "rejected":
        # A rejected patch is terminal: it cannot be flipped back to approved.
        raise HTTPException(
            status_code=409,
            detail="Patch was rejected and cannot be re-approved",
        )
    elif patch.status not in ("validated", "validation_failed"):
        patch.status = "approved"
    patch.approved_by = decided_by
    if request.decision == "approved":
        patch.approved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.add(approval)
    db.add(patch)
    db.commit()
    db.refresh(approval)
    return approval
