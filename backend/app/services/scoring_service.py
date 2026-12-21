"""Four-parameter intelligence scoring (PRD Section 5).

Deterministic, evidence-based scoring. Missing evidence is reported as
unavailable (None) — never silently converted into a perfect score.
Overall = weighted average (default 25/25/25/25); weights are configurable.

Evidence sources:
  * Endpoint Health       — AST cyclomatic complexity per symbol (stdlib AST;
                            radon used when installed).
  * Code Similarity       — normalized AST body comparison across functions
                            (duplicate implementations lower the score).
  * Execution Flexibility — module coupling: import count + shared-state
                            (global/nonlocal) declarations per file.
  * Code Efficiency       — detected findings penalty (dead code / dead waits)
                            once detection has produced evidence.
"""

from __future__ import annotations

import ast
import os
from typing import Optional

from sqlalchemy.orm import Session

from app.models.file import File
from app.models.finding import Finding
from app.models.project import Project
from app.models.score import Score
from app.models.symbol import Symbol

DEFAULT_WEIGHTS = {
    "endpoint_health": 0.25,
    "code_similarity": 0.25,
    "execution_flexibility": 0.25,
    "code_efficiency": 0.25,
}

_FINDING_PENALTY = {"high": 10, "medium": 6, "low": 3}


def _clamp(value: Optional[float]) -> Optional[int]:
    if value is None:
        return None
    return max(0, min(100, round(value)))


# --------------------------------------------------------------------- helpers
def _read_source(project: Project, file_orm: File) -> Optional[str]:
    if not project.local_path:
        return None
    path = (
        file_orm.path
        if os.path.isabs(file_orm.path)
        else os.path.join(project.local_path, file_orm.path)
    )
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def _parse(source: str) -> Optional[ast.AST]:
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError):
        return None


def _function_keys(tree: ast.AST) -> list[str]:
    """Normalized structural signature for every function/method body."""
    keys: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = list(node.body)
            # Ignore docstrings so documentation-only changes do not hide clones.
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(getattr(body[0], "value", None), ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                body = body[1:]
            args_sig = ast.dump(node.args, include_attributes=False)
            body_sig = ast.dump(ast.Module(body=body, type_ignores=[]), include_attributes=False)
            keys.append(f"{args_sig}|{body_sig}")
    return keys


def _project_files(db: Session, project: Project) -> list[File]:
    return db.query(File).filter(File.project_id == project.id).all()


def _symbol_in_project(db: Session, project: Project, symbol_id: int) -> Optional[Symbol]:
    return (
        db.query(Symbol)
        .join(File, Symbol.file_id == File.id)
        .filter(Symbol.id == symbol_id, File.project_id == project.id)
        .first()
    )


def _project_symbols(db: Session, project: Project) -> list[Symbol]:
    return (
        db.query(Symbol)
        .join(File, Symbol.file_id == File.id)
        .filter(File.project_id == project.id)
        .all()
    )


def _avg_complexity_health(complexities: list[Optional[int]]) -> Optional[int]:
    values = [c for c in complexities if isinstance(c, (int, float))]
    if not values:
        return None
    avg = sum(values) / len(values)
    return _clamp(100 - (avg - 1) * 4)


# ----------------------------------------------------------- 1. endpoint health
def compute_endpoint_health(
    db: Session, project: Project, component_type: str, component_id: int
) -> Optional[int]:
    if component_type in ("function", "endpoint", "method"):
        sym = _symbol_in_project(db, project, component_id)
        if sym is None or sym.cyclomatic_complexity is None:
            return None
        return _clamp(100 - (sym.cyclomatic_complexity - 1) * 5)

    if component_type == "class":
        sym = _symbol_in_project(db, project, component_id)
        if sym is None:
            return None
        # Class health = average complexity of its methods in the same file range.
        siblings = [
            s
            for s in db.query(Symbol)
            .filter(
                Symbol.file_id == sym.file_id,
                Symbol.symbol_type == "method",
            )
            .all()
            if s.line_start >= sym.line_start
            and s.line_end <= (sym.line_end or sym.line_start)
        ]
        if not siblings:
            return None
        return _avg_complexity_health([s.cyclomatic_complexity for s in siblings])

    if component_type == "file":
        file_orm = (
            db.query(File)
            .filter(File.id == component_id, File.project_id == project.id)
            .first()
        )
        if file_orm is None:
            return None
        syms = db.query(Symbol).filter(Symbol.file_id == file_orm.id).all()
        return _avg_complexity_health([s.cyclomatic_complexity for s in syms])

    if component_type == "project":
        syms = _project_symbols(db, project)
        return _avg_complexity_health([s.cyclomatic_complexity for s in syms])

    return None


# ------------------------------------------------------------ 2. code similarity
def _similarity_source_score(source: Optional[str]) -> Optional[int]:
    if source is None:
        return None
    tree = _parse(source)
    if tree is None:
        return None
    keys = _function_keys(tree)
    if not keys:
        return None
    unique = len(set(keys))
    return _clamp((unique / len(keys)) * 100)


def compute_code_similarity(
    db: Session, project: Project, component_type: str, component_id: int
) -> Optional[int]:
    if component_type == "file":
        file_orm = (
            db.query(File)
            .filter(File.id == component_id, File.project_id == project.id)
            .first()
        )
        if file_orm is None:
            return None
        return _similarity_source_score(_read_source(project, file_orm))

    if component_type == "project":
        all_keys: list[str] = []
        for f in _project_files(db, project):
            source = _read_source(project, f)
            if source is None:
                continue
            tree = _parse(source)
            if tree is not None:
                all_keys.extend(_function_keys(tree))
        if not all_keys:
            return None
        return _clamp((len(set(all_keys)) / len(all_keys)) * 100)

    if component_type in ("function", "endpoint", "method"):
        sym = _symbol_in_project(db, project, component_id)
        if sym is None:
            return None
        file_orm = db.query(File).filter(File.id == sym.file_id).first()
        if file_orm is None:
            return None
        source = _read_source(project, file_orm)
        if source is None:
            return None
        tree = _parse(source)
        if tree is None:
            return None
        keys = _function_keys(tree)
        if not keys:
            return None
        # How many project functions share this function's structural signature.
        target = None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name == sym.name and node.lineno == sym.line_start:
                    target = _function_keys_from_nodes([node])
                    break
        if not target or target[0] not in keys:
            return None
        project_keys: list[str] = []
        for f in _project_files(db, project):
            src = _read_source(project, f)
            t = _parse(src) if src is not None else None
            if t is not None:
                project_keys.extend(_function_keys(t))
        duplicates = sum(1 for k in project_keys if k == target[0])
        return _clamp(100 if duplicates <= 1 else 100 * (1 / duplicates))

    return None


def _function_keys_from_nodes(nodes: list[ast.AST]) -> list[str]:
    keys: list[str] = []
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = list(node.body)
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(getattr(body[0], "value", None), ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                body = body[1:]
            args_sig = ast.dump(node.args, include_attributes=False)
            body_sig = ast.dump(
                ast.Module(body=body, type_ignores=[]), include_attributes=False
            )
            keys.append(f"{args_sig}|{body_sig}")
    return keys


# ------------------------------------------------------ 3. execution flexibility
def _flexibility_source_score(source: Optional[str]) -> Optional[int]:
    if source is None:
        return None
    tree = _parse(source)
    if tree is None:
        return None
    imports = 0
    shared_state = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports += 1
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            shared_state += 1
    score = 100 - imports * 8 - shared_state * 10
    return _clamp(score)


def compute_execution_flexibility(
    db: Session, project: Project, component_type: str, component_id: int
) -> Optional[int]:
    if component_type == "file":
        file_orm = (
            db.query(File)
            .filter(File.id == component_id, File.project_id == project.id)
            .first()
        )
        if file_orm is None:
            return None
        return _flexibility_source_score(_read_source(project, file_orm))

    if component_type == "project":
        values: list[int] = []
        for f in _project_files(db, project):
            score = _flexibility_source_score(_read_source(project, f))
            if score is not None:
                values.append(score)
        if not values:
            return None
        return _clamp(sum(values) / len(values))

    return None


# ---------------------------------------------------------- 4. code efficiency
def _finding_penalty(finding: Finding) -> int:
    if finding.detection_type == "dead_wait":
        if finding.classification == "protective":
            return 0
        if finding.classification == "suspicious":
            return 5
        return 8
    return _FINDING_PENALTY.get((finding.confidence or "").lower(), 4)


def compute_code_efficiency(
    db: Session, project: Project, component_type: str, component_id: int
) -> Optional[int]:
    # Evidence exists only after detection produced at least one finding.
    # With zero findings we cannot distinguish "clean code" from "detection
    # never ran", so the score is reported unavailable (None).
    findings = db.query(Finding).filter(Finding.project_id == project.id).all()
    if not findings:
        return None

    if component_type == "file":
        file_orm = (
            db.query(File)
            .filter(File.id == component_id, File.project_id == project.id)
            .first()
        )
        if file_orm is None:
            return None
        penalty = sum(_finding_penalty(f) for f in findings if f.file_id == file_orm.id)
        return _clamp(100 - penalty)

    if component_type == "project":
        return _clamp(100 - sum(_finding_penalty(f) for f in findings))

    if component_type in ("function", "endpoint", "method"):
        sym = _symbol_in_project(db, project, component_id)
        if sym is None:
            return None
        relevant = [
            f
            for f in findings
            if f.file_id == sym.file_id
            and f.line_start is not None
            and sym.line_start is not None
            and f.line_start <= (sym.line_end or sym.line_start)
            and (f.line_end or f.line_start) >= sym.line_start
        ]
        return _clamp(100 - sum(_finding_penalty(f) for f in relevant))

    return None


# ------------------------------------------------------------------------ facade
def compute_scores(
    db: Session,
    project: Project,
    component_type: str,
    component_id: int,
    weights: Optional[dict] = None,
) -> Score:
    effective_weights = dict(DEFAULT_WEIGHTS)
    if weights:
        effective_weights.update({k: v for k, v in weights.items() if k in DEFAULT_WEIGHTS})

    endpoint_health = compute_endpoint_health(db, project, component_type, component_id)
    code_similarity = compute_code_similarity(db, project, component_type, component_id)
    execution_flexibility = compute_execution_flexibility(
        db, project, component_type, component_id
    )
    code_efficiency = compute_code_efficiency(db, project, component_type, component_id)

    evidence_missing = {
        "endpoint_health": endpoint_health is None,
        "code_similarity": code_similarity is None,
        "execution_flexibility": execution_flexibility is None,
        "code_efficiency": code_efficiency is None,
    }
    scored = {
        "endpoint_health": endpoint_health,
        "code_similarity": code_similarity,
        "execution_flexibility": execution_flexibility,
        "code_efficiency": code_efficiency,
    }
    available = [v * effective_weights[k] for k, v in scored.items() if v is not None]
    weight_sum = sum(effective_weights[k] for k, v in scored.items() if v is not None)
    overall = (sum(available) / weight_sum) if available and weight_sum else None

    score = Score(
        project_id=project.id,
        component_type=component_type,
        component_id=component_id,
        endpoint_health=endpoint_health,
        code_similarity=code_similarity,
        execution_flexibility=execution_flexibility,
        code_efficiency=code_efficiency,
        overall_score=(round(overall, 2) if overall is not None else None),
        weights=effective_weights,
        evidence_missing=evidence_missing,
    )
    db.add(score)
    db.commit()
    db.refresh(score)
    return score


def compute_project_score(db: Session, project: Project) -> Score:
    return compute_scores(db, project, "project", project.id, DEFAULT_WEIGHTS)
