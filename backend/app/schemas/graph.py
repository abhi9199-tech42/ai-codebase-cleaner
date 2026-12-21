"""Graph schemas (PRD Section 4)."""

from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GraphNodeOut(BaseModel):
    id: int
    node_type: str
    label: str
    node_key: str
    properties: dict

    model_config = ConfigDict(from_attributes=True)


class GraphEdgeOut(BaseModel):
    id: int
    source_node_id: int
    target_node_id: int
    edge_type: str  # imports | function_calls | inheritance | ...
    confidence: str  # certain | inferred
    evidence: Optional[str] = None
    analysis_method: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class GraphOut(BaseModel):
    project_id: UUID
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
