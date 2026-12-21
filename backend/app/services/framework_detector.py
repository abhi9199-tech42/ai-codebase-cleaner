"""Framework detection: FastAPI, Flask, Django.

Inspects imports and project files to identify the web framework in use.
Returns "none" when no supported framework is detected (PRD Section 3).
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from typing import Optional

FRAMEWORKS = ("fastapi", "flask", "django")

# Strong signals: import names and characteristic files.
FRAMEWORK_IMPORTS = {
    "fastapi": {"fastapi", "fastapi.routing", "fastapi.applications"},
    "flask": {"flask"},
    "django": {"django", "django.conf", "django.core.wsgi"},
}
FRAMEWORK_FILES = {
    "fastapi": set(),
    "flask": set(),
    "django": {"manage.py", "wsgi.py", "asgi.py", "urls.py", "settings.py"},
}


@dataclass
class FrameworkResult:
    framework: str  # fastapi | flask | django | none
    confidence: float  # 0.0 – 1.0
    hints: list[str] = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.hints is None:
            self.hints = []


def _extract_top_level_imports(source: str) -> set[str]:
    """Return top-level module names imported in a Python source file."""
    modules: set[str] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return modules
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0].lower())
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module.split(".")[0].lower())
    return modules


def detect_framework(source_files: list[tuple[str, str]]) -> FrameworkResult:
    """Detect framework from (rel_path, source) pairs.

    `source_files` is a list of (repository-relative path, file contents).
    """
    hint_scores: dict[str, int] = {fw: 0 for fw in FRAMEWORKS}
    hints: list[str] = []

    for rel_path, source in source_files:
        basename = os.path.basename(rel_path)
        imports = _extract_top_level_imports(source)

        for fw in FRAMEWORKS:
            if imports & FRAMEWORK_IMPORTS[fw]:
                hint_scores[fw] += 2
                hints.append(f"{rel_path}: imports {fw}")
            if basename in FRAMEWORK_FILES.get(fw, set()):
                hint_scores[fw] += 1
                hints.append(f"{rel_path}: characteristic {fw} file")

    # Specific decorator/pattern signals for stronger confidence.
    for rel_path, source in source_files:
        imports = _extract_top_level_imports(source)
        if (
            "FastAPI(" in source
            or "APIRouter(" in source
            or ("@app.get(" in source and "flask" not in imports)
        ):
            hint_scores["fastapi"] += 2
            hints.append(f"{rel_path}: FastAPI pattern")
        if (
            "Flask(__name__" in source
            or "Blueprint(" in source
            or ("@app.route(" in source and "fastapi" not in imports)
        ):
            hint_scores["flask"] += 2
            hints.append(f"{rel_path}: Flask pattern")
        if "urlpatterns" in source and "django" in source.lower():
            hint_scores["django"] += 2
            hints.append(f"{rel_path}: Django urlpatterns")

    best = max(hint_scores, key=hint_scores.get) if hint_scores else "none"
    best_score = hint_scores[best]
    if best_score == 0:
        return FrameworkResult(framework="none", confidence=0.0, hints=[])

    total = sum(hint_scores.values()) or 1
    confidence = min(0.95, best_score / (total * 2) + 0.5)
    return FrameworkResult(framework=best, confidence=round(confidence, 2), hints=hints[:20])
