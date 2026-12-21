"""Project schemas."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectImportRequest(BaseModel):
    source_type: str = Field(..., description="github | git | zip | local")
    source_url: Optional[str] = Field(None, description="GitHub/Git repository URL")
    name: Optional[str] = Field(None, description="Project display name")
    local_path: Optional[str] = Field(None, description="Local project directory (server-side)")
    zip_file_path: Optional[str] = Field(None, description="ZIP file path (server-side)")
    team_id: Optional[int] = Field(
        None,
        description="Team ID (PRD Section 18). Caller must be a member; project is bound to this team.",
    )


class ProjectImportResponse(BaseModel):
    project_id: UUID
    name: str
    source_type: str
    status: str
    message: str


class ProjectBase(BaseModel):
    name: str
    source_type: str
    source_url: Optional[str] = None
    local_path: Optional[str] = None
    framework: str = "none"
    status: str = "importing"
    commit_hash: Optional[str] = None
    total_files: int = 0
    total_functions: int = 0
    total_endpoints: int = 0


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    framework: Optional[str] = None
    status: Optional[str] = None


class ProjectOut(ProjectBase):
    id: int
    public_id: UUID
    baseline_snapshot_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectListOut(BaseModel):
    projects: list[ProjectOut]
    total: int
