"""Snapshot schemas."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SnapshotOut(BaseModel):
    id: int
    public_id: UUID
    commit_hash: Optional[str] = None
    file_hashes: dict[str, str]
    dependency_info: dict[str, Any]
    analysis_metadata: dict[str, Any]
    is_immutable: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SnapshotCreate(BaseModel):
    commit_hash: Optional[str] = None
    file_hashes: dict[str, str]
    dependency_info: dict[str, Any] = {}
    analysis_metadata: dict[str, Any] = {}
