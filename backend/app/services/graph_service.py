"""Architecture graph builder (PRD Section 4).

Builds the codebase dependency graph from scanned files and parsed symbols:
nodes = Project, Folder, File, Function, Class, Method, API endpoint ...
edges = imports, function calls (inferred), inheritance (certain), etc.

Every edge carries a confidence classification (certain | inferred) plus
evidence and the analysis method used. Original source is never modified.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.file import File
from app.models.graph import GraphEdge, GraphNode
from app.models.project import Project
from app.models.symbol import Symbol

NODE_FILE = "file"
NODE_FUNCTION = "function"
NODE_CLASS = "class"
NODE_METHOD = "method"
NODE_ENDPOINT = "api_endpoint"
NODE_FOLDER = "folder"
NODE_PROJECT = "project"

EDGE_IMPORTS = "imports"
EDGE_INHERITANCE = "inheritance"
EDGE_FUNCTION_CALLS = "function_calls"
EDGE_EXECUTION = "execution_relationships"

CONF_CERTAIN = "certain"
CONF_INFERRED = "inferred"


def _folder_key(rel_path: str) -> str:
    parts = rel_path.replace("\\", "/").split("/")
    return "/".join(parts[:-1]) if len(parts) > 1 else "root"


def build_graph(
    db: Session,
    project: Project,
    files: list[File],
    symbols_by_file: dict[int, list[Symbol]],
    import_map: Optional[dict[int, list[str]]] = None,
    max_nodes: Optional[int] = None,
    max_edges: Optional[int] = None,
) -> None:
    """Populate graph_nodes and graph_edges for a project.

    `import_map` maps file.id -> list of imported module names (from parser).

    ``max_nodes`` and ``max_edges`` cap the graph size to prevent resource
    exhaustion from attacker-controlled imports. When a cap is reached, the
    remaining nodes/edges are not created.
    """
    max_nodes = max_nodes if max_nodes is not None else settings.MAX_GRAPH_NODES
    max_edges = max_edges if max_edges is not None else settings.MAX_GRAPH_EDGES

    db.query(GraphEdge).filter(GraphEdge.project_id == project.id).delete()
    db.query(GraphNode).filter(GraphNode.project_id == project.id).delete()
    db.flush()

    project_node = GraphNode(
        project_id=project.id,
        node_type=NODE_PROJECT,
        label=project.name,
        node_key=f"project:{project.public_id}",
        properties={"framework": project.framework, "status": project.status},
    )
    db.add(project_node)
    db.flush()

    node_count = 1  # project node
    edge_count = 0

    folder_nodes: dict[str, GraphNode] = {}
    file_nodes: dict[int, GraphNode] = {}
    for f in files:
        if node_count >= max_nodes:
            break
        folder = _folder_key(f.path)
        if folder not in folder_nodes:
            fn = GraphNode(
                project_id=project.id,
                node_type=NODE_FOLDER,
                label=folder,
                node_key=f"folder:{project.public_id}:{folder}",
                properties={"path": folder},
            )
            db.add(fn)
            db.flush()
            folder_nodes[folder] = fn
            node_count += 1

        fn = GraphNode(
            project_id=project.id,
            node_type=NODE_FILE,
            label=f.path,
            node_key=f"file:{project.public_id}:{f.path}",
            properties={
                "language": f.language,
                "size_bytes": f.size_bytes,
                "is_entry_point": f.is_entry_point,
                "folder": folder,
            },
        )
        db.add(fn)
        db.flush()
        file_nodes[f.id] = fn
        node_count += 1

        if edge_count >= max_edges:
            break
        db.add(
            GraphEdge(
                project_id=project.id,
                source_node_id=folder_nodes[folder].id,
                target_node_id=fn.id,
                edge_type=EDGE_EXECUTION,
                confidence=CONF_CERTAIN,
                evidence="containment",
                analysis_method="scanner",
            )
        )
        edge_count += 1

        for sym in symbols_by_file.get(f.id, []):
            if node_count >= max_nodes:
                break
            sn = GraphNode(
                project_id=project.id,
                node_type=sym.symbol_type,
                label=sym.name,
                node_key=f"symbol:{project.public_id}:{f.id}:{sym.id}",
                properties={
                    "qualified_name": sym.qualified_name,
                    "line_start": sym.line_start,
                    "line_end": sym.line_end,
                    "is_api_endpoint": sym.is_api_endpoint,
                    "http_method": sym.http_method,
                    "route_path": sym.route_path,
                    "complexity": sym.cyclomatic_complexity,
                },
            )
            db.add(sn)
            db.flush()
            node_count += 1

            if edge_count >= max_edges:
                break
            db.add(
                GraphEdge(
                    project_id=project.id,
                    source_node_id=fn.id,
                    target_node_id=sn.id,
                    edge_type=EDGE_EXECUTION,
                    confidence=CONF_CERTAIN,
                    evidence="defined in file",
                    analysis_method="ast",
                )
            )
            edge_count += 1

            if edge_count >= max_edges:
                break
            db.add(
                GraphEdge(
                    project_id=project.id,
                    source_node_id=sn.id,
                    target_node_id=fn.id,
                    edge_type=EDGE_EXECUTION,
                    confidence=CONF_CERTAIN,
                    evidence="defined in file",
                    analysis_method="ast",
                )
            )
            edge_count += 1

    file_path_to_id = {f.path: f.id for f in files}
    import_map = import_map or {}
    for f in files:
        if edge_count >= max_edges:
            break
        imported = import_map.get(f.id, [])
        src_node = file_nodes[f.id]
        for mod in imported:
            if edge_count >= max_edges:
                break
            target_path = _resolve_module_to_file(mod, file_path_to_id)
            if target_path is None:
                continue
            tgt_file_id = file_path_to_id[target_path]
            tgt_node = file_nodes[tgt_file_id]
            db.add(
                GraphEdge(
                    project_id=project.id,
                    source_node_id=src_node.id,
                    target_node_id=tgt_node.id,
                    edge_type=EDGE_IMPORTS,
                    confidence=CONF_CERTAIN,
                    evidence=f"import {mod}",
                    analysis_method="ast",
                )
            )
            edge_count += 1

    db.commit()


def _resolve_module_to_file(module: str, file_path_to_id: dict[str, int]) -> Optional[str]:
    candidates = [
        module,
        module.replace(".", "/") + ".py",
        module.replace(".", "/") + "/__init__.py",
    ]
    for cand in candidates:
        if cand in file_path_to_id:
            return cand
    return None
