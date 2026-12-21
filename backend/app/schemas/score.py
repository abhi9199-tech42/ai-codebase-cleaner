"""Four-parameter score schemas (PRD Section 5)."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ScoreBase(BaseModel):
    component_type: str = Field(..., description="file | function | class | endpoint | project")
    component_id: int
    endpoint_health: Optional[int] = Field(None, ge=0, le=100)
    code_similarity: Optional[int] = Field(None, ge=0, le=100)
    execution_flexibility: Optional[int] = Field(None, ge=0, le=100)
    code_efficiency: Optional[int] = Field(None, ge=0, le=100)
    weights: dict[str, float] = {
        "endpoint_health": 0.25,
        "code_similarity": 0.25,
        "execution_flexibility": 0.25,
        "code_efficiency": 0.25,
    }
    evidence_missing: dict[str, Any] = {}


class ScoreOut(ScoreBase):
    id: int
    overall_score: Optional[float] = None
    calculated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ScoreComputeRequest(BaseModel):
    component_type: Optional[str] = None  # provided via URL path
    component_id: Optional[int] = None  # provided via URL path
    weights: dict[str, float] = {
        "endpoint_health": 0.25,
        "code_similarity": 0.25,
        "execution_flexibility": 0.25,
        "code_efficiency": 0.25,
    }
