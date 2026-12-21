"""Immutable baseline snapshot ORM model.

PRD Section 3 / BUILD_PLAN Phase 1: contains the original commit/source
snapshot, per-file SHA-256 hashes, dependency information, and analysis
metadata. Snapshots are immutable and recoverable.
"""

from typing import Annotated, Optional
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class Snapshot(Base, TimestampMixin):
    __tablename__ = "snapshots"

    id: Mapped[intpk]
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    # Original commit hash (git) or content-addressed snapshot id.
    commit_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    # Map of file path -> SHA-256 hash (content-addressed immutability).
    file_hashes: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    # Resolved dependencies at snapshot time.
    dependency_info: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    # Analysis metadata (framework, parser stats, tool versions).
    analysis_metadata: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)

    is_immutable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(
        back_populates="snapshots", foreign_keys="Snapshot.project_id"
    )
