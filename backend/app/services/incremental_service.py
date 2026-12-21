"""Incremental re-analysis (PRD Section 5 / Phase 5: Product Expansion).

Re-analyzes only the files that changed since the last snapshot, instead of
re-importing the whole project. Compares per-file SHA-256 hashes stored in
the baseline snapshot against the current on-disk files, re-parses changed or
new files, removes symbols for deleted files, and rebuilds the project graph.

The original project source is never modified.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models.file import File
from app.models.graph import GraphEdge, GraphNode
from app.models.project import Project
from app.models.symbol import Symbol
from app.models.snapshot import Snapshot
from app.services.analysis_pipeline import parse_cached, read_source
from app.services.graph_service import build_graph
from app.services.scanner import CODE_LANGUAGES, scan_project


def changed_files(
    db: Session,
    project_id: int,
    scanned: list,
) -> tuple[list, list, list]:
    """Partition scanned files into (unchanged, changed_or_new, deleted).

    `scanned` is the current on-disk scan result (list of ScannedFile with
    `path`, `abs_path`, `sha256`, `language`). Compares against
    `File.sha256` for files already persisted for `project_id`.
    """
    stored: dict[str, File] = {
        f.path: f for f in db.query(File).filter(File.project_id == project_id).all()
    }
    stored_paths = set(stored.keys())
    current_paths = {sf.path for sf in scanned}

    deleted_paths = sorted(stored_paths - current_paths)
    deleted = [stored[p] for p in deleted_paths if p in stored]

    unchanged: list = []
    changed: list = []
    for sf in scanned:
        prev = stored.get(sf.path)
        if prev is None or prev.sha256 != sf.sha256:
            changed.append(sf)
        else:
            unchanged.append(sf)

    return unchanged, changed, deleted


def remove_file_symbols(db: Session, orm_file: File) -> None:
    """Drop all graph/symbol rows for a file being removed or replaced."""
    db.query(Symbol).filter(Symbol.file_id == orm_file.id).delete()
    db.query(GraphEdge).filter(
        GraphEdge.project_id == orm_file.project_id
    ).delete()
    db.query(GraphNode).filter(
        GraphNode.project_id == orm_file.project_id
    ).delete()
    db.flush()


def incremental_reanalyze(
    db: Session,
    project: Project,
    root_path: str,
    symbol_budget: Optional[int] = None,
) -> dict:
    """Incrementally re-analyze `project` against `root_path`.

    Returns a summary dict: files_scanned, unchanged, changed, deleted,
    symbols_reparsed, graph_nodes, graph_edges.
    """
    from app.core.config import settings

    if symbol_budget is None:
        symbol_budget = settings.MAX_SYMBOLS_PER_PROJECT

    scanned = scan_project(
        root_path,
        max_file_size_mb=settings.MAX_FILE_SIZE_MB,
        max_files=settings.MAX_IMPORTED_FILES,
    )
    unchanged, changed, deleted = changed_files(db, project.id, scanned)

    # --- remove deleted files and their rows ---
    removed_paths = []
    for orm_file in deleted:
        removed_paths.append(orm_file.path)
        db.delete(orm_file)
    db.flush()

    # --- re-parse changed/new files ---
    file_orm_map: dict[str, File] = {
        f.path: f for f in db.query(File).filter(File.project_id == project.id).all()
    }
    symbols_by_file: dict[int, list[Symbol]] = {}
    import_map: dict[int, list[str]] = {}
    symbols_reparsed = 0
    remaining_budget = symbol_budget

    for sf in changed:
        orm_file = file_orm_map.get(sf.path)
        if orm_file is None:
            orm_file = File(
                project_id=project.id,
                path=sf.path,
                language=sf.language,
                size_bytes=sf.size_bytes,
                sha256=sf.sha256,
                is_python=sf.language == "python",
                is_entry_point=False,
                parsed=False,
                framework_hints="[]",
            )
            db.add(orm_file)
            db.flush()
        else:
            orm_file.language = sf.language
            orm_file.size_bytes = sf.size_bytes
            orm_file.sha256 = sf.sha256

        if sf.language in CODE_LANGUAGES:
            source = read_source(sf.abs_path)
            result = parse_cached(source, sf.path, sf.language, sf.sha256)
            orm_file.parsed = result.parsed
            orm_file.parse_error = result.parse_error
            orm_file.framework_hints = (
                [f"parse_error:{result.parse_error}"] if result.parse_error else []
            )
            db.add(orm_file)
            db.flush()

            orm_symbols: list[Symbol] = []
            for sym in result.symbols:
                if remaining_budget <= 0:
                    break
                orm_sym = Symbol(
                    file_id=orm_file.id,
                    symbol_type=sym.symbol_type,
                    name=sym.name,
                    qualified_name=sym.qualified_name,
                    line_start=sym.line_start,
                    line_end=sym.line_end,
                    docstring=sym.docstring,
                    cyclomatic_complexity=sym.cyclomatic_complexity,
                    is_async=sym.is_async,
                    is_api_endpoint=sym.is_api_endpoint,
                    http_method=sym.http_method,
                    route_path=sym.route_path,
                    decorators=sym.decorators,
                    returns_annotation=sym.returns_annotation,
                )
                db.add(orm_sym)
                orm_symbols.append(orm_sym)
                remaining_budget -= 1
            if orm_symbols:
                db.flush()
            symbols_by_file[orm_file.id] = orm_symbols
            symbols_reparsed += len(orm_symbols)
            import_map[orm_file.id] = result.imports
        file_orm_map[sf.path] = orm_file

    # For unchanged files, reload their existing symbols so the graph is complete.
    for sf in unchanged:
        orm_file = file_orm_map.get(sf.path)
        if orm_file is None:
            continue
        syms = db.query(Symbol).filter(Symbol.file_id == orm_file.id).all()
        symbols_by_file[orm_file.id] = syms
        import_map[orm_file.id] = []

    db.flush()

    # --- rebuild graph for the project (reflects all current files/symbols) ---
    all_files = list(file_orm_map.values())
    build_graph(
        db,
        project,
        all_files,
        symbols_by_file,
        import_map,
        max_nodes=settings.MAX_GRAPH_NODES,
        max_edges=settings.MAX_GRAPH_EDGES,
    )

    # --- update snapshot file hashes ---
    snapshot = (
        db.query(Snapshot)
        .filter(Snapshot.project_id == project.id)
        .order_by(Snapshot.id.desc())
        .first()
    )
    if snapshot is not None:
        snapshot.file_hashes = {sf.path: sf.sha256 for sf in scanned}
        db.add(snapshot)

    # --- project totals ---
    project.total_files = len(scanned)
    project.total_functions = sum(
        1
        for syms in symbols_by_file.values()
        for s in syms
        if s.symbol_type in ("function", "method", "api_endpoint")
    )
    project.total_endpoints = sum(
        1 for syms in symbols_by_file.values() for s in syms if s.symbol_type == "api_endpoint"
    )
    project.status = "analyzed"
    db.add(project)
    db.commit()
    db.refresh(project)

    node_count = db.query(GraphNode).filter(GraphNode.project_id == project.id).count()
    edge_count = db.query(GraphEdge).filter(GraphEdge.project_id == project.id).count()

    return {
        "project_id": str(project.public_id),
        "files_scanned": len(scanned),
        "unchanged": len(unchanged),
        "changed": len(changed),
        "deleted": len(deleted),
        "removed_paths": removed_paths,
        "symbols_reparsed": symbols_reparsed,
        "graph_nodes": node_count,
        "graph_edges": edge_count,
        "message": "Incremental re-analysis complete.",
    }
