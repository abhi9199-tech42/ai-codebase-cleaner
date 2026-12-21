"""Architecture graph endpoint (PRD Section 4)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, check_project_ownership, get_db
from app.core.config import settings
from app.models.graph import GraphEdge, GraphNode

router = APIRouter()


@router.get("/projects/{project_id}")
def get_graph(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(settings.GRAPH_DEFAULT_PAGE_SIZE, ge=1, le=settings.GRAPH_MAX_PAGE_SIZE),
):
    project = check_project_ownership(db, project_id, api_key)
    offset = (page - 1) * page_size
    nodes_q = db.query(GraphNode).filter(GraphNode.project_id == project.id)
    edges_q = db.query(GraphEdge).filter(GraphEdge.project_id == project.id)
    total_nodes = nodes_q.count()
    total_edges = edges_q.count()
    nodes = nodes_q.offset(offset).limit(page_size).all()
    edges = edges_q.offset(offset).limit(page_size).all()
    return {
        "project_id": str(project_id),
        "page": page,
        "page_size": page_size,
        "nodes": [
            {
                "id": n.id,
                "node_type": n.node_type,
                "label": n.label,
                "node_key": n.node_key,
                "properties": (
                    {
                        **(n.properties or {}),
                        "status": project.status,
                        "framework": project.framework,
                    }
                    if n.node_type == "project"
                    else (n.properties or {})
                ),
            }
            for n in nodes
        ],
        "edges": [
            {
                "id": e.id,
                "source_node_id": e.source_node_id,
                "target_node_id": e.target_node_id,
                "edge_type": e.edge_type,
                "confidence": e.confidence,
                "evidence": e.evidence,
                "analysis_method": e.analysis_method,
            }
            for e in edges
        ],
        "node_count": total_nodes,
        "edge_count": total_edges,
        "returned_nodes": len(nodes),
        "returned_edges": len(edges),
        "has_more_nodes": (offset + page_size) < total_nodes,
        "has_more_edges": (offset + page_size) < total_edges,
    }
