"""Change history endpoint (PRD Section 14; Phase 3/4).

Derives the change history from patch proposals and their latest approval
decision, including diffs, risk factors, impact report and validation evidence.
Original source is never modified by the history itself.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, get_db
from app.models.approval import Approval
from app.models.patch import Patch
from app.models.project import Project

router = APIRouter()


@router.get("/")
def list_history(
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    patches = (
        db.query(Patch)
        .join(Project, Patch.project_id == Project.id)
        .filter(Project.owner_api_key == api_key)
        .order_by(Patch.created_at.desc())
        .all()
    )
    history = []
    for patch in patches:
        latest = (
            db.query(Approval)
            .filter(Approval.patch_id == patch.id)
            .order_by(Approval.created_at.desc())
            .first()
        )
        history.append(
            {
                "id": patch.id,
                "public_id": str(patch.public_id),
                "project_id": patch.project_id,
                "project_public_id": str(patch.project.public_id) if patch.project else None,
                "finding_id": patch.finding_id,
                "description": patch.description,
                "mode": patch.mode,
                "status": patch.status,
                "risk_score": patch.risk_score,
                "risk_classification": patch.risk_classification,
                "approval_required": patch.approval_required,
                "approved_by": patch.approved_by,
                "approved_at": patch.approved_at,
                "decision": latest.decision if latest else None,
                "decided_by": latest.decided_by if latest else None,
                "comments": latest.comments if latest else None,
                "branch": f"ai-cleaner/{patch.public_id}",
                "diff": patch.diff,
                "changes": patch.changes or [],
                "affected_components": patch.affected_components or [],
                "risk_factors": patch.risk_factors or {},
                "impact_report": patch.impact_report or {},
                "characterization_tests": patch.characterization_tests or {},
                "baseline_tests": patch.baseline_tests or {},
                "validation_report": patch.validation_report or {},
                "applied_in_sandbox": patch.applied_in_sandbox,
                "created_at": patch.created_at.isoformat() if patch.created_at else None,
            }
        )
    return {"history": history, "total": len(history)}
