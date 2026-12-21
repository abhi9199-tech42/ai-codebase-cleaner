"""Flakiness gate test for a timing-sensitive patch without sleep removal."""

from __future__ import annotations

import difflib
from uuid import UUID

from conftest import import_local

ORIGINAL_TIMING = """import time

MODE = "fast"


def delay():
    time.sleep(0.01)
    return MODE
"""

PROPOSED_TIMING = """import time

MODE = "slow"


def delay():
    time.sleep(0.02)
    return MODE
"""

TEST_TIMING = """from pathlib import Path

from app.timing import MODE, delay


def test_timing_behavior():
    if MODE == "slow":
        marker = Path(".flaky_marker")
        if marker.exists():
            raise AssertionError("flaky timing regression")
        marker.write_text("seen", encoding="utf-8")
    delay()
"""


def test_flakiness_gate_runs_on_timing_patch_without_sleep_removal(
    client, make_project, monkeypatch
):
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.models.patch import Patch
    from app.models.project import Project

    root = make_project(
        {
            "app/__init__.py": "",
            "app/timing.py": ORIGINAL_TIMING,
            "tests/test_timing.py": TEST_TIMING,
        },
        name="timing-flakiness",
    )
    project_public_id = import_local(client, root, name="timing-flakiness")["project_id"]

    diff = "".join(
        difflib.unified_diff(
            ORIGINAL_TIMING.splitlines(keepends=True),
            PROPOSED_TIMING.splitlines(keepends=True),
            fromfile="a/app/timing.py",
            tofile="b/app/timing.py",
        )
    )
    assert "sleep(" in ORIGINAL_TIMING and "sleep(" in PROPOSED_TIMING

    db = SessionLocal()
    try:
        project = (
            db.query(Project)
            .filter(Project.public_id == UUID(project_public_id))
            .one()
        )
        patch = Patch(
            project_id=project.id,
            mode="A",
            description="Timing adjustment: lengthen delay and change mode",
            original_implementation=ORIGINAL_TIMING,
            proposed_implementation=PROPOSED_TIMING,
            diff=diff,
            changes=[
                {
                    "path": "app/timing.py",
                    "original": ORIGINAL_TIMING,
                    "proposed": PROPOSED_TIMING,
                    "diff": diff,
                    "change_type": "modify",
                }
            ],
            affected_components=["app/timing.py"],
            risk_factors={},
            impact_report={"transformation_type": "timing_adjustment"},
            characterization_tests={},
            owner_api_key=settings.API_KEY,
            status="pending",
        )
        db.add(patch)
        db.commit()
        db.refresh(patch)
        patch_public_id = str(patch.public_id)
    finally:
        db.close()

    monkeypatch.setattr(settings, "SANDBOX_FLAKINESS_RUNS", 3)
    response = client.post(
        f"/api/v1/validation/run/{project_public_id}/{patch_public_id}"
    )
    assert response.status_code == 200, response.text
    report = response.json()

    steps = {step["name"]: step for step in report["steps"]}
    unit_step = next(s for name, s in steps.items() if name.startswith("6."))
    gate_step = next(s for name, s in steps.items() if name.startswith("10."))
    assert unit_step["passed"] is True
    assert gate_step["passed"] is False
    assert "timing-sensitive" in gate_step["name"].lower()
    assert "repeated" in gate_step["detail"].lower()

    repeated = report["behavior_comparison"]["repeated_tests"]
    assert repeated["runs"] == 3
    assert repeated["configured_max"] == 50
    assert repeated["baseline_failures"] == 0
    assert repeated["patched_failures"] >= 1
    assert repeated["new_flakiness"] == repeated["patched_failures"]
    assert repeated["baseline_isolated"] is True
    assert repeated["patched_isolated"] is True
    assert report["overall_passed"] is False
