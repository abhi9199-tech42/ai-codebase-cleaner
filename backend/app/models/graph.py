"""Graph node / edge ORM models.

PRD Section 4 — Intelligent Codebase Graph.

Nodes: Project, Folder, File, Function, Class, Method, API endpoint,
Database, External service, Dependency.
Edges: Imports, Function calls, Inheritance, Data flow, API communication,
Shared dependencies, Execution relationships.

Every edge carries a confidence classification (certain | inferred) plus
evidence and the analysis method used (PRD Section 4, edge confidence).
"""

from typing import Annotated, Optional

from sqlalchemy import ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.project import intpk


class GraphNode(Base):
    __tablename__ = "graph_nodes"

    id: Mapped[intpk]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    node_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # project | folder | file | function | class | method | api_endpoint | database | external_service | dependency
    label: Mapped[str] = mapped_column(String(512), nullable=False)
    # Stable opaque identifier for the node within the project graph.
    node_key: Mapped[str] = mapped_column(String(512), nullable=False)

    properties: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="graph_nodes")


class GraphEdge(Base):
    __tablename__ = "graph_edges"

    id: Mapped[intpk]
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    source_node_id: Mapped[int] = mapped_column(ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    target_node_id: Mapped[int] = mapped_column(ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True)

    edge_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # imports | function_calls | inheritance | data_flow | api_communication | shared_dependencies | execution_relationships
    confidence: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # certain | inferred
    evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    analysis_method: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="graph_edges")
    source_node: Mapped["GraphNode"] = relationship(foreign_keys=[source_node_id], lazy="joined")
    target_node: Mapped["GraphNode"] = relationship(foreign_keys=[target_node_id], lazy="joined")
