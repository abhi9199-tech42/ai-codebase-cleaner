"""Dependency impact prediction, risk scoring & approval policy (PRD Section 9).

Risk (0–100) = 0.25×Change Scope + 0.25×Dependency Exposure
             + 0.20×Behavioral Uncertainty + 0.15×Test Coverage Gap
             + 0.15×Security & Data Sensitivity.

Each factor is normalised 0–100 (higher = riskier).
Thresholds: 0–29 Low, 30–59 Medium, 60–100 High.
Always-approve categories: public API, DB schema, security/auth-sensitive,
externally observable behaviour, structural refactoring.

Every impact report contains the 9 required elements (PRD Section 9):
description, original implementation, proposed implementation, affected
components, certain + inferred dependencies, potential breaking changes, risk
score, required tests, approval requirements.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy.orm import Session

from app.models.file import File
from app.models.graph import GraphEdge, GraphNode
from app.models.patch import Patch
from app.models.symbol import Symbol

if TYPE_CHECKING:  # pragma: no cover
    from app.models.project import Project
    from app.services.transformation_engine import TransformationProposal

ALWAYS_APPROVE = {
    "public_api",
    "database_schema",
    "security_sensitive",
    "authentication",
    "externally_observable_behavior",
    "structural_refactor",
}

RISK_LOW = "low"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"

WEIGHTS = {
    "change_scope": 0.25,
    "dependency_exposure": 0.25,
    "behavioral_uncertainty": 0.20,
    "test_coverage_gap": 0.15,
    "security_data_sensitivity": 0.15,
}

_SECURITY_PATTERNS = re.compile(
    r"\b(auth|authenticate|authorization|login|password|passwd|secret|token|jwt|oauth|"
    r"crypto|encrypt|decrypt|permission|session|payment|billing|admin|credential|api_key)\b",
    re.IGNORECASE,
)
_DB_PATTERNS = re.compile(
    r"\b(sqlalchemy|psycopg|sqlite3|create_engine|sessionmaker|CREATE\s+TABLE|ALTER\s+TABLE|"
    r"DROP\s+TABLE|migrations?|db\.query|db\.commit)\b",
    re.IGNORECASE,
)
_EXTERNAL_MODULES = {
    "requests",
    "httpx",
    "aiohttp",
    "boto3",
    "botocore",
    "stripe",
    "openai",
    "anthropic",
    "redis",
    "pymongo",
    "kafka",
    "celery",
    "smtplib",
    "twilio",
    "sendgrid",
}
_SENSITIVE_PATH_HINTS = ("auth", "security", "crypto", "secret", "payment", "billing", "migrations", "models")


def classify_risk(score: int) -> str:
    if score <= 29:
        return RISK_LOW
    if score <= 59:
        return RISK_MEDIUM
    return RISK_HIGH


def compute_risk_score(
    scope: int = 0,
    dependency_exposure: int = 0,
    behavioral_uncertainty: int = 0,
    test_coverage_gap: int = 0,
    security_data_sensitivity: int = 0,
) -> int:
    score = (
        WEIGHTS["change_scope"] * scope
        + WEIGHTS["dependency_exposure"] * dependency_exposure
        + WEIGHTS["behavioral_uncertainty"] * behavioral_uncertainty
        + WEIGHTS["test_coverage_gap"] * test_coverage_gap
        + WEIGHTS["security_data_sensitivity"] * security_data_sensitivity
    )
    return max(0, min(100, round(score)))


def _clamp(value: float) -> int:
    return max(0, min(100, int(round(value))))


def _changed_line_numbers(diff: str) -> set[int]:
    """Line numbers in the original file touched by a unified diff."""
    lines: set[int] = set()
    current: Optional[int] = None
    for raw in (diff or "").splitlines():
        match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", raw)
        if match:
            current = int(match.group(1))
            continue
        if current is None:
            continue
        if raw.startswith("---") or raw.startswith("+++"):
            continue
        if raw.startswith("-"):
            lines.add(current)
            current += 1
        elif raw.startswith("+"):
            # added line: attribute to the current original line position
            lines.add(current)
        elif raw.startswith(" "):
            current += 1
    return lines


def _collect_graph_dependencies(
    db: Session, project: "Project", file_ids: list[int], file_paths: list[str]
) -> dict[str, Any]:
    pid = str(project.public_id)
    nodes = db.query(GraphNode).filter(GraphNode.project_id == project.id).all()
    node_by_id = {n.id: n for n in nodes}
    relevant_ids: set[int] = set()
    path_set = set(file_paths)
    for node in nodes:
        if node.node_type == "file":
            # node_key: file:<project_public_id>:<path>
            parts = node.node_key.split(":", 2)
            path = parts[2] if len(parts) == 3 else ""
            if path in path_set:
                relevant_ids.add(node.id)
    # Symbol nodes belonging to affected files (node_key symbol:<pid>:<file_id>:<sym_id>).
    file_id_strs = {f":{fid}:" for fid in file_ids}
    for node in nodes:
        if node.node_type != "file" and node.node_key.startswith("symbol:"):
            if any(token in node.node_key for token in file_id_strs):
                relevant_ids.add(node.id)

    certain: list[dict[str, Any]] = []
    inferred: list[dict[str, Any]] = []
    if relevant_ids:
        edges = (
            db.query(GraphEdge)
            .filter(GraphEdge.project_id == project.id)
            .filter(
                (GraphEdge.source_node_id.in_(relevant_ids))
                | (GraphEdge.target_node_id.in_(relevant_ids))
            )
            .all()
        )
        for edge in edges:
            source = node_by_id.get(edge.source_node_id)
            target = node_by_id.get(edge.target_node_id)
            entry = {
                "source": source.label if source else str(edge.source_node_id),
                "source_type": source.node_type if source else None,
                "target": target.label if target else str(edge.target_node_id),
                "target_type": target.node_type if target else None,
                "edge_type": edge.edge_type,
                "confidence": edge.confidence,
                "evidence": edge.evidence,
                "analysis_method": edge.analysis_method,
            }
            (certain if edge.confidence == "certain" else inferred).append(entry)
    return {
        "certain": certain[:50],
        "inferred": inferred[:50],
        "certain_count": len(certain),
        "inferred_count": len(inferred),
    }


def _existing_test_files(db: Session, project: "Project") -> list[str]:
    from app.services.scanner import is_test_file

    return sorted(f.path for f in project.files if is_test_file(f.path))


def _analyze_source_risk(changes: list[Any]) -> dict[str, Any]:
    text_parts: list[str] = []
    db_hits: list[str] = []
    external: set[str] = set()
    security_hits: list[str] = []
    sensitive_paths: list[str] = []
    for change in changes:
        path = change.path
        proposed = change.proposed or ""
        original = change.original or ""
        combined = proposed + "\n" + original
        text_parts.append(combined)
        if _SECURITY_PATTERNS.search(combined) or any(
            hint in path.lower() for hint in _SENSITIVE_PATH_HINTS
        ):
            sensitive_paths.append(path)
            security_hits.append(path)
        if _DB_PATTERNS.search(combined) or path.endswith("models.py") or "migrations" in path:
            db_hits.append(path)
        for line in proposed.splitlines():
            stripped = line.strip()
            if stripped.startswith("import ") or stripped.startswith("from "):
                token = stripped.split()[1].split(".")[0].strip(",")
                if token in _EXTERNAL_MODULES:
                    external.add(token)
    return {
        "sensitive_files": sorted(set(security_hits)),
        "database_files": sorted(set(db_hits)),
        "external_modules": sorted(external),
        "security_hit": bool(security_hits),
    }


def build_impact_report(
    db: Session, project: "Project", proposal: "TransformationProposal"
) -> dict[str, Any]:
    """Build the complete 9-element impact report for a proposal."""
    changes = proposal.changes
    changed_paths = [c.path for c in changes]
    new_files = [c.path for c in changes if c.original == ""]
    lines_added = 0
    lines_removed = 0
    for change in changes:
        diff = change.diff or ""
        for line in diff.splitlines():
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+"):
                lines_added += 1
            elif line.startswith("-"):
                lines_removed += 1
    changed_lines = lines_added + lines_removed

    # --- Affected symbols & line ranges ---
    file_orms = {
        f.path: f
        for f in db.query(File).filter(File.project_id == project.id).all()
    }
    affected_file_ids = [file_orms[p].id for p in changed_paths if p in file_orms]
    affected_functions: list[dict[str, Any]] = []
    affected_classes: list[dict[str, Any]] = []
    affected_endpoints: list[dict[str, Any]] = []
    for change in changes:
        file_orm = file_orms.get(change.path)
        if file_orm is None:
            continue
        changed_lines_set = _changed_line_numbers(change.diff)
        for sym in (
            db.query(Symbol)
            .filter(Symbol.file_id == file_orm.id)
            .order_by(Symbol.line_start.asc())
            .all()
        ):
            touches = any(sym.line_start <= ln <= sym.line_end for ln in changed_lines_set)
            if not touches:
                continue
            entry = {
                "name": sym.name,
                "qualified_name": sym.qualified_name,
                "file": change.path,
                "lines": [sym.line_start, sym.line_end],
                "symbol_type": sym.symbol_type,
            }
            if sym.symbol_type in ("function", "method"):
                affected_functions.append(entry)
            elif sym.symbol_type == "class":
                affected_classes.append(entry)
            if sym.is_api_endpoint:
                affected_endpoints.append(
                    {**entry, "http_method": sym.http_method, "route_path": sym.route_path}
                )

    removed_symbols = list(proposal.removed_symbols or [])
    moved_symbols = list(proposal.moved_symbols or [])
    added_symbols = list(proposal.added_symbols or [])
    for sym in removed_symbols:
        target = affected_classes if sym.get("symbol_type") == "class" else affected_functions
        target.append(
            {
                "name": sym.get("name"),
                "qualified_name": sym.get("qualified_name"),
                "file": changes[0].path if changes else None,
                "removed": True,
                "public": sym.get("public", True),
            }
        )

    graph_deps = _collect_graph_dependencies(db, project, affected_file_ids, changed_paths)
    risk_scan = _analyze_source_risk(changes)
    test_files = _existing_test_files(db, project)
    characterization = proposal.characterization_tests or {}
    char_generated = bool(characterization.get("generated"))
    has_existing_tests = bool(test_files)
    if has_existing_tests:
        test_gap = 25
        test_gap_rationale = (
            f"{len(test_files)} existing test file(s) discovered; coverage depth unknown before validation."
        )
    else:
        test_gap = 100
        test_gap_rationale = (
            "No existing tests discovered. "
            + (
                "Characterization tests were generated from baseline behaviour and require approval."
                if char_generated
                else "Characterization tests could not be generated."
            )
        )

    # ------------------------------------------------------------ risk factors
    mode_b = proposal.mode == "B"
    mode_b_extra = 25 if mode_b else 0
    scope = _clamp(
        8
        + changed_lines * 2
        + max(0, len(changes) - 1) * 10
        + len(new_files) * 12
        + mode_b_extra
        + len(removed_symbols) * 4
    )
    scope_rationale = (
        f"{len(changes)} file(s), {len(new_files)} new file(s), {lines_added} line(s) added, "
        f"{lines_removed} line(s) removed"
        + (", Mode B structural refactor" if mode_b else "")
        + "."
    )

    dep_certain = graph_deps["certain_count"]
    dep_inferred = graph_deps["inferred_count"]
    dependency_exposure = _clamp(
        10
        + dep_certain * 4
        + dep_inferred * 6
        + len(affected_endpoints) * 8
        + len(moved_symbols) * 5
        + (15 if mode_b else 0)
    )
    dep_rationale = (
        f"{dep_certain} certain and {dep_inferred} inferred graph edge(s) touch affected components; "
        f"{len(affected_endpoints)} endpoint(s), {len(moved_symbols)} moved symbol(s)."
    )

    behavioral = _clamp(
        proposal.behavioral_uncertainty_hint
        + (0 if has_existing_tests else 10)
        + (15 if proposal.public_api_change else 0)
        + (10 if moved_symbols else 0)
    )
    behavioral_rationale = (
        f"Base uncertainty {proposal.behavioral_uncertainty_hint} for transformation "
        f"'{proposal.transformation_type}'"
        + ("; public API change (+15)" if proposal.public_api_change else "")
        + ("; symbols moved between modules (+10)" if moved_symbols else "")
        + ("; no existing test suite (+10)" if not has_existing_tests else "")
        + "."
    )

    security = 65 if risk_scan["security_hit"] else 5
    security_rationale = (
        "Sensitive keywords/paths detected in affected code or migrations."
        if risk_scan["security_hit"]
        else "No authentication, security, secret, payment or data-sensitivity signals detected."
    )

    factors = {
        "change_scope": {
            "value": scope,
            "weight": WEIGHTS["change_scope"],
            "weighted": round(scope * WEIGHTS["change_scope"], 2),
            "rationale": scope_rationale,
        },
        "dependency_exposure": {
            "value": dependency_exposure,
            "weight": WEIGHTS["dependency_exposure"],
            "weighted": round(dependency_exposure * WEIGHTS["dependency_exposure"], 2),
            "rationale": dep_rationale,
        },
        "behavioral_uncertainty": {
            "value": behavioral,
            "weight": WEIGHTS["behavioral_uncertainty"],
            "weighted": round(behavioral * WEIGHTS["behavioral_uncertainty"], 2),
            "rationale": behavioral_rationale,
        },
        "test_coverage_gap": {
            "value": test_gap,
            "weight": WEIGHTS["test_coverage_gap"],
            "weighted": round(test_gap * WEIGHTS["test_coverage_gap"], 2),
            "rationale": test_gap_rationale,
        },
        "security_data_sensitivity": {
            "value": security,
            "weight": WEIGHTS["security_data_sensitivity"],
            "weighted": round(security * WEIGHTS["security_data_sensitivity"], 2),
            "rationale": security_rationale,
        },
    }
    score = compute_risk_score(
        scope=scope,
        dependency_exposure=dependency_exposure,
        behavioral_uncertainty=behavioral,
        test_coverage_gap=test_gap,
        security_data_sensitivity=security,
    )
    classification = classify_risk(score)

    # -------------------------------------------------- approval requirements
    reasons: list[str] = []
    tags: list[str] = []
    if mode_b:
        tags.append("structural_refactor")
        reasons.append("Structural refactors always require explicit developer approval.")
    if proposal.public_api_change or any(s.get("public") for s in removed_symbols):
        tags.append("public_api")
        public_names = [s.get("name") for s in removed_symbols if s.get("public")]
        reasons.append(
            "Removes public interface symbol(s): "
            + (", ".join(str(n) for n in public_names) if public_names else "public API")
            + "."
        )
    if security >= 50:
        tags.append("security_sensitive")
        reasons.append("Security/data-sensitive code is affected.")
    if risk_scan["database_files"]:
        tags.append("database_schema")
        reasons.append("Database interaction or schema-related files are affected.")
    if score >= 30:
        reasons.append(
            f"Risk score {score} ({classification}) requires developer approval (threshold 30)."
        )
    if char_generated and not proposal.static_proof:
        reasons.append(
            "No existing tests: generated characterization tests require developer approval."
        )
    approval_required = bool(reasons)
    if approval_required and proposal.mode == "A" and score < 30 and not char_generated:
        reasons.append("Change is not covered by deterministic static proof.")

    # ------------------------------------------------------- breaking changes
    breaking: list[str] = []
    if removed_symbols:
        for sym in removed_symbols:
            breaking.append(
                f"Removes {sym.get('symbol_type', 'symbol')} '{sym.get('name')}' from "
                f"{changed_paths[0] if changed_paths else 'module'}"
                + (" (public name — external callers may break)." if sym.get("public") else " (private/unreferenced).")
            )
    if mode_b:
        breaking.extend(
            [
                "Extracted symbols now live in a new module; references to their __module__/source location change.",
                "Module-level globals referenced by extracted definitions are copied statically and must be reviewed.",
            ]
        )
    if proposal.transformation_type == "dead_wait":
        breaking.append(
            "Removed wait may have masked a timing dependency; repeated tests (flakiness gate) must pass."
        )
    if not breaking:
        breaking.append("None identified by static analysis; validation gates confirm behaviour preservation.")

    # ------------------------------------------------------ affected sections
    dependencies_count = len(changes)
    affected_components = {
        "files": changed_paths,
        "functions": affected_functions,
        "classes": affected_classes,
        "endpoints": affected_endpoints,
        "dependencies": {
            "changed_file_count": dependencies_count,
            "certain_edges": dep_certain,
            "inferred_edges": dep_inferred,
            "external_modules": risk_scan["external_modules"],
        },
        "test_coverage": {
            "existing_test_files": test_files,
            "has_existing_tests": has_existing_tests,
            "characterization_tests_generated": char_generated,
            "coverage_gap_score": test_gap,
        },
        "database": risk_scan["database_files"],
        "external_integrations": risk_scan["external_modules"],
        "public_api": {
            "changed": bool(proposal.public_api_change or removed_symbols or moved_symbols),
            "removed_symbols": removed_symbols,
            "moved_symbols": moved_symbols,
            "added_symbols": added_symbols,
            "public_interface_preserved": not proposal.public_api_change,
        },
        "behavioral_changes": breaking,
    }

    # ---------------------------------------------------------- required tests
    required_tests: list[str] = []
    if test_files:
        required_tests.append("Run existing tests in gVisor sandbox: " + ", ".join(test_files))
    if char_generated:
        required_tests.append(
            "Run generated characterization tests (tests/test_characterization.py) in gVisor sandbox"
        )
    required_tests.extend(
        [
            "Syntax check (compileall) inside gVisor sandbox",
            "Static AST analysis of patched workspace",
            "Compare observable behaviour against baseline probe",
        ]
    )
    if proposal.transformation_type == "dead_wait":
        required_tests.append("Repeated test runs for timing-sensitive change (flakiness gate, up to 50x)")
    if mode_b:
        required_tests.append("Regression tests covering all extracted symbols and re-exported imports")
    if not test_files and not char_generated:
        required_tests.append("Deterministic static-proof review (no behavioural test coverage available)")

    # ------------------------------------------------ before/after comparison
    before_after = {
        "files_changed": len(changes),
        "files": changed_paths,
        "new_files": new_files,
        "lines_added": lines_added,
        "lines_removed": lines_removed,
        "lines_changed": changed_lines,
        "symbols_removed": [s.get("name") for s in removed_symbols],
        "symbols_added": [s.get("name") for s in added_symbols],
        "symbols_moved": moved_symbols,
        "public_api_preserved": not proposal.public_api_change,
    }

    behavior_preservation = {
        "static_proof": proposal.static_proof,
        "transformation_type": proposal.transformation_type,
        "existing_tests": test_files,
        "characterization_tests": {
            "generated": char_generated,
            "available": bool(characterization.get("available")),
            "path": characterization.get("path"),
            "requires_approval": characterization.get("requires_approval", False),
            "reason": characterization.get("reason"),
            "baseline_probe": characterization.get("baseline_probe"),
        },
        "claims_full_behavior_preservation": False,
        "requires_validation": True,
        "notes": (
            "Full behaviour preservation is not claimed until the 12-step sandbox validation "
            "pipeline passes. "
            + (
                "Change is restricted to a deterministic static-proof transformation."
                if proposal.static_proof
                else "Change is not statically provable and needs behavioural tests + developer approval."
            )
        ),
    }

    return {
        "version": "phase3-v1",
        "mode": proposal.mode,
        # 1. Change description
        "change_description": proposal.description,
        "transformation_type": proposal.transformation_type,
        # 2. Original implementation
        "original_implementation": proposal.original_implementation,
        # 3. Proposed implementation
        "proposed_implementation": proposal.proposed_implementation,
        # 4. Affected components
        "affected_components": affected_components,
        # 5. Certain & inferred dependencies
        "certain_dependencies": graph_deps["certain"],
        "inferred_dependencies": graph_deps["inferred"],
        "dependencies": {
            "certain": graph_deps["certain"],
            "inferred": graph_deps["inferred"],
            "certain_count": dep_certain,
            "inferred_count": dep_inferred,
        },
        # 6. Potential breaking changes
        "potential_breaking_changes": breaking,
        "breaking_changes": breaking,
        # 7. Risk score
        "risk": {
            "score": score,
            "classification": classification,
            "factors": factors,
            "formula": "0.25*scope + 0.25*dependency_exposure + 0.20*behavioral_uncertainty + 0.15*test_coverage_gap + 0.15*security_data_sensitivity",
            "thresholds": {"low": "0-29", "medium": "30-59", "high": "60-100"},
        },
        "risk_score": score,
        "risk_classification": classification,
        # 8. Required tests
        "required_tests": required_tests,
        # 9. Approval requirements
        "approval": {
            "required": approval_required,
            "reasons": reasons,
            "always_approve_tags": sorted(set(tags)),
            "auto_delivery_allowed": (not approval_required and score < 30),
            "policy": "Low risk (0-29) may auto-deliver only if every mandatory validation gate passes; Medium/High, Mode B structural refactors, public API/DB/security/behavioral changes always require developer approval.",
        },
        "approval_required": approval_required,
        "approval_reasons": reasons,
        # Extras
        "before_after_comparison": before_after,
        "behavior_preservation": behavior_preservation,
        "proposed_architecture": proposal.architecture or None,
        "characterization_tests": characterization or {},
        "existing_tests": test_files,
        "dependencies_summary": {
            "certain_count": dep_certain,
            "inferred_count": dep_inferred,
        },
    }


# ---------------------------------------------------------------------------
# Legacy helpers retained for Phase 2 callers / patches without impact_report
# ---------------------------------------------------------------------------


def requires_approval(patch: Patch, risk_score: int) -> bool:
    if risk_score >= 30:
        return True
    if patch.mode == "B":
        return True
    tags: set[str] = set()
    components = patch.affected_components or []
    if isinstance(components, list):
        for item in components:
            if isinstance(item, str):
                tags.add(item)
            elif isinstance(item, dict):
                tags.update(str(v) for v in item.values())
    if ALWAYS_APPROVE & tags:
        return True
    return False


def impact_report(patch: Patch, risk_score: int) -> dict:
    if isinstance(patch.impact_report, dict) and patch.impact_report:
        return patch.impact_report
    return {
        "change_description": patch.description,
        "risk_score": risk_score,
        "risk_classification": classify_risk(risk_score),
        "approval_required": requires_approval(patch, risk_score),
        "affected_components": patch.affected_components or [],
        "mode": patch.mode,
    }
