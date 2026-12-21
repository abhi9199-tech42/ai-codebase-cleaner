"""Controlled delivery endpoint (PRD Section 13 / Phase 4)."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.services.delivery_service import create_delivery_branch

router = APIRouter()


@router.post("/branch/{project_id}")
def create_branch(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    project = check_project_ownership(db, project_id, api_key)
    delivery = create_delivery_branch(str(project_id), [])
    return {
        "project_id": str(project_id),
        "branch": delivery.branch,
        "pull_request_url": delivery.pull_request_url,
        "note": "Original branch untouched (Phase 4).",
    }
