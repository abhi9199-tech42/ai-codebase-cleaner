"""Approval schemas (PRD Section 13)."""

from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ApprovalRequest(BaseModel):
    decision: str  # approved | rejected
    decided_by: Optional[str] = None
    comments: Optional[str] = None


class ApprovalOut(BaseModel):
    id: int
    patch_id: int  # references patches.id (integer PK)
    decision: str
    decided_by: Optional[str] = None
    comments: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
