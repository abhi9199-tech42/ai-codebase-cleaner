"""Change history ORM model (PRD Section 14).

Every modification keeps: file snapshots, line-level diffs, modification IDs,
AI operation IDs, dependency relationships, test results, approval history,
Git commit references. Supports dependency-aware rollback.
"""

from typing import Optional

from sqlalchemy import ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class History(Base, TimestampMixin):
    __tablename__ = "history"

    id: Mapped[intpk]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    modification_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    ai_operation_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    dependency_relationships: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    test_results: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    git_commit_ref: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    branch: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    pull_request_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    rollback_info: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="history")
