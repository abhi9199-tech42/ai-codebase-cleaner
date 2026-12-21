"""Project ORM model.

Represents an imported codebase. Original source is never modified during
analysis (PRD core principle #2).
"""

from datetime import datetime
from typing import Annotated, Optional
import uuid
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, String, Text, UUID, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

intpk = Annotated[int, mapped_column(primary_key=True)]


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[intpk]
    # Stable public identifier.
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # github | git | zip | local
    source_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    local_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    # Framework detection result: fastapi | flask | django | none
    framework: Mapped[str] = mapped_column(String(32), default="none", nullable=False)

    # Import / analysis status: importing | analyzed | analysis_failed | ...
    status: Mapped[str] = mapped_column(String(32), default="importing", nullable=False)

    # Immutable baseline reference (commit hash for git; content hash otherwise).
    commit_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    baseline_snapshot_id: Mapped[Optional[int]] = mapped_column(ForeignKey("snapshots.id"), nullable=True)

    total_files: Mapped[int] = mapped_column(default=0, nullable=False)
    total_functions: Mapped[int] = mapped_column(default=0, nullable=False)
    total_endpoints: Mapped[int] = mapped_column(default=0, nullable=False)

    # Per-resource ownership: the API key that imported/owns this project.
    # Used for authorization on project-scoped routes (PRD Section 18).
    owner_api_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    # Organization / team controls (PRD Section 18). A project belongs to at
    # most one team within one organization. NULL team/organization means the
    # project is not subject to team-level RBAC (backward compatible).
    team_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )


    # ------------------------------------------------------------------ rels
    files: Mapped[list["File"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    snapshots: Mapped[list["Snapshot"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        foreign_keys="Snapshot.project_id",
    )
    graph_nodes: Mapped[list["GraphNode"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    graph_edges: Mapped[list["GraphEdge"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    scores: Mapped[list["Score"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    findings: Mapped[list["Finding"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    patches: Mapped[list["Patch"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    history: Mapped[list["History"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    baseline_snapshot: Mapped[Optional["Snapshot"]] = relationship(
        foreign_keys=[baseline_snapshot_id], lazy="joined"
    )
    team: Mapped[Optional["Team"]] = relationship(back_populates="projects", foreign_keys=[team_id])
    organization: Mapped[Optional["Organization"]] = relationship(
        back_populates="projects", foreign_keys=[organization_id]
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Project(id={self.id}, name={self.name!r}, framework={self.framework})>"
