"""File schemas."""

from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FileOut(BaseModel):
    id: int
    public_id: UUID
    path: str
    language: str
    size_bytes: int
    sha256: Optional[str] = None
    is_python: bool
    is_entry_point: bool
    parsed: bool
    parse_error: Optional[str] = None
    framework_hints: list[str] = []

    model_config = ConfigDict(from_attributes=True)


class FileListOut(BaseModel):
    files: list[FileOut]
    total: int
