"""Four-parameter intelligence score ORM model.

PRD Section 5: Endpoint Health, Code Similarity, Execution Flexibility,
Code Efficiency (each 0–100). Overall = weighted average (default 25/25/25/25).
Missing evidence is reported as unavailable (None), never a perfect score.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.project import intpk


class Score(Base):
    __tablename__ = "scores"

    id: Mapped[intpk]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    component_type: Mapped[str] = mapped_column(String(64), nullable=False)  # file | function | class | endpoint | project
    component_id: Mapped[int] = mapped_column(Integer, nullable=False)

    endpoint_health: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    code_similarity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    execution_flexibility: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    code_efficiency: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    overall_score: Mapped[Optional[float]] = mapped_column(Integer, nullable=True)

    weights: Mapped[dict[str, float]] = mapped_column(
        JSON,
        default=lambda: {
            "endpoint_health": 0.25,
            "code_similarity": 0.25,
            "execution_flexibility": 0.25,
            "code_efficiency": 0.25,
        },
        nullable=False,
    )
    evidence_missing: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict, nullable=False)

    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="scores")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<Score(id={self.id}, component={self.component_type}/{self.component_id}, "
            f"overall={self.overall_score})>"
        )
