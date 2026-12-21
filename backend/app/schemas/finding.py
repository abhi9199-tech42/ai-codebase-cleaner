"""Finding schemas (PRD Sections 7 & 8)."""

from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FindingOut(BaseModel):
    id: int
    public_id: UUID
    file_id: Optional[int] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    detection_type: str
    confidence: str  # high | medium | low
    classification: Optional[str] = None  # provably_dead | suspicious | protective
    explanation: Optional[str] = None
    estimated_delay_ms: Optional[int] = None
    evidence: dict[str, Any] = {}
    proposed_diff: Optional[str] = None
    validation_requirements: list[str] = []
    status: str  # reported | flagged | approved | rejected | applied

    model_config = ConfigDict(from_attributes=True)


class FindingListOut(BaseModel):
    findings: list[FindingOut]
    total: int
