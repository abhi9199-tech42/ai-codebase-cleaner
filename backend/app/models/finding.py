"""Finding ORM model — dead code, dead waits, unnecessary lines, etc.

PRD Sections 7 & 8: detection categories with confidence levels
(high/medium/low) and wait classifications (provably_dead/suspicious/protective).
"""

from typing import Annotated, Optional
import uuid

from sqlalchemy import ForeignKey, Integer, JSON, String, Text, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class Finding(Base, TimestampMixin):
    __tablename__ = "findings"

    id: Mapped[intpk]
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id: Mapped[Optional[int]] = mapped_column(ForeignKey("files.id", ondelete="SET NULL"), nullable=True, index=True)

    line_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    line_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    detection_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # dead_code | unused_import | unused_variable | duplicate_function | redundant_condition | unreachable_code | dead_wait | unnecessary_line | ...
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)  # high | medium | low
    classification: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # provably_dead | suspicious | protective

    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    estimated_delay_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    proposed_diff: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    validation_requirements: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    # Status: reported | flagged | approved | rejected | applied
    status: Mapped[str] = mapped_column(String(32), default="reported", nullable=False)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="findings")
    file: Mapped[Optional["File"]] = relationship(back_populates="findings")
