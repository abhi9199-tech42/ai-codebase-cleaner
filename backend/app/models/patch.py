"""Patch / modification ORM model.

PRD Section 6: Mode A micro-fix and Mode B structural refactor.
Every patch carries a full before/after diff, risk score, and approval state.
"""

from typing import Annotated, Optional
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class Patch(Base, TimestampMixin):
    __tablename__ = "patches"

    id: Mapped[intpk]
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    finding_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("findings.id", ondelete="SET NULL"), nullable=True, index=True
    )

    mode: Mapped[str] = mapped_column(String(16), nullable=False)  # A (micro-fix) | B (structural refactor)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    original_implementation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    proposed_implementation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    diff: Mapped[str] = mapped_column(Text, default="", nullable=False)  # unified diff

    # Phase 3: complete per-file before/after changes + impact/validation evidence.
    changes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    affected_components: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    risk_factors: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    impact_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    risk_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 0–100
    risk_classification: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)  # low | medium | high

    approval_required: Mapped[bool] = mapped_column(default=False, nullable=False)
    # Status: pending | approved | rejected | validated | validation_failed | applied | rolled_back
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)

    approved_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Characterization tests generated when the baseline has no tests.
    characterization_tests: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    baseline_tests: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    validation_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    applied_in_sandbox: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Per-resource ownership: the API key that created this patch.
    owner_api_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="patches")
    approvals: Mapped[list["Approval"]] = relationship(back_populates="patch", cascade="all, delete-orphan")
