"""Four-parameter scoring endpoints (PRD Section 5)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.models.score import Score
from app.schemas.score import ScoreComputeRequest, ScoreOut
from app.services.scoring_service import compute_scores

router = APIRouter()


@router.post(
    "/projects/{project_id}/components/{component_type}/{component_id}",
    response_model=ScoreOut,
)
def compute_component_score(
    project_id: UUID,
    component_type: str,
    component_id: int,
    request: ScoreComputeRequest,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    valid = ("file", "function", "class", "endpoint", "project")
    if component_type not in valid:
        raise HTTPException(status_code=400, detail="Invalid component type")
    return compute_scores(
        db, project, component_type, component_id, request.weights
    )


@router.get("/projects/{project_id}/scores", response_model=list[ScoreOut])
def list_scores(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    return db.query(Score).filter(Score.project_id == project.id).all()
