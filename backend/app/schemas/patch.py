"""Patch / modification schemas (PRD Sections 6 & 9)."""

from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PatchOut(BaseModel):
    id: int
    public_id: UUID
    project_id: int
    finding_id: Optional[int] = None
    mode: str  # A | B
    description: str
    original_implementation: Optional[str] = None
    proposed_implementation: Optional[str] = None
    diff: str = ""
    changes: list[dict[str, Any]] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)
    risk_factors: dict[str, Any] = Field(default_factory=dict)
    impact_report: dict[str, Any] = Field(default_factory=dict)
    risk_score: Optional[int] = Field(None, ge=0, le=100)
    risk_classification: Optional[str] = None  # low | medium | high
    approval_required: bool = False
    status: str  # pending | approved | rejected | validated | validation_failed | applied | rolled_back
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    characterization_tests: dict[str, Any] = Field(default_factory=dict)
    baseline_tests: dict[str, Any] = Field(default_factory=dict)
    validation_report: dict[str, Any] = Field(default_factory=dict)
    applied_in_sandbox: bool = False
    created_at: Optional[Any] = None
    updated_at: Optional[Any] = None

    model_config = ConfigDict(from_attributes=True)


class PatchListOut(BaseModel):
    patches: list[PatchOut]
    total: int
