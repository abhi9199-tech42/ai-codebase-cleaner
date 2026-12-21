"""Phase 3 tests: gVisor sandbox boundary, Mode A/B proposals, 9-element
impact reports, characterization tests and the 12-step validation pipeline."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from conftest import import_local

MAIN_PY = '''from fastapi import FastAPI
import os
import time

app = FastAPI()

@app.get("/ping")
def ping():
    return {"ok": True, "value": compute(2)}

def compute(x):
    time.sleep(2)
    y = y
    z = x + 1
    return z
    print("unreachable")
'''

ORDER_SERVICE_PY = '''class OrderService:
    def price(self, amount):
        return amount * 2

    def label(self, name):
        return f"order:{name}"

def top_helper(v):
    return v + 1
'''

WAITS_PY = '''import time

def dead_fn():
    time.sleep(2)
    return 1

def conditional(flag):
    if flag:
        time.sleep(1)
    return flag

def retry_wait():
    # retry backoff
    time.sleep(1)
'''


def _hashes(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ("__pycache__", ".pytest_cache"))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            out[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _phase3_project(make_project, name="phase3-demo"):
    return make_project(
        {
            "app/__init__.py": "",
            "app/main.py": MAIN_PY,
            "app/services/__init__.py": "",
            "app/services/order_service.py": ORDER_SERVICE_PY,
            "requirements.txt": "fastapi\n",
        },
        name=name,
    )


def _findings(client, project_id):
    return client.get(f"/api/v1/detection/projects/{project_id}/findings").json()["findings"]


def test_sandbox_status_and_real_gvisor_isolation(client, make_project):
    root = _phase3_project(make_project, "sandbox-demo")
    original = _hashes(root)
    project_id = import_local(client, root, name="sandbox-demo")["project_id"]

    status = client.get("/api/v1/sandbox/status")
    assert status.status_code == 200
    st = status.json()
    assert st["runtime"] == "gvisor"
    assert st["available"] is True
    assert st["isolated"] is True
    assert st["network"] == "none"
    assert st["rootless"] is True
    assert st["platform"] == "ptrace"
    assert "gVisor" in st["isolation_boundary"]
    assert st["version"]

    command = [
        "/bin/sh",
        "-c",
        "pwd; ls; echo leaked > /workspace/leak.txt; cat /workspace/leak.txt; "
        "if [ -e /tmp/opencode ]; then echo HOST_VISIBLE; else echo HOST_HIDDEN; fi",
    ]
    res = client.post(
        "/api/v1/sandbox/run",
        json={"command": command, "project_id": project_id, "require_isolated": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["isolated"] is True
    assert body["runtime"] == "gvisor"
    assert body["network"] == "none"
    assert body["returncode"] == 0
    assert "/workspace" in body["stdout"]
    assert "app" in body["stdout"]
    assert "leaked" in body["stdout"]
    assert "HOST_HIDDEN" in body["stdout"]
    assert "HOST_VISIBLE" not in body["stdout"]

    # Writes inside the sandbox never reach the host project tree.
    assert not (root / "leak.txt").exists()
    assert not (root / "app" / "leak.txt").exists()
    assert _hashes(root) == original

    net_script = (
        "import socket\n"
        "s = socket.socket()\n"
        "s.settimeout(2)\n"
        "try:\n"
        "    s.connect(('1.1.1.1', 80))\n"
        "    print('CONNECTED')\n"
        "except OSError as exc:\n"
        "    print('BLOCKED', type(exc).__name__, exc)\n"
    )
    net = client.post(
        "/api/v1/sandbox/run",
        json={
            "command": ["/venv/bin/python", "-c", net_script],
            "project_id": project_id,
            "require_isolated": True,
        },
    ).json()
    assert net["isolated"] is True
    assert "BLOCKED" in net["stdout"] or "FAILED" in net["stdout"]
    assert "CONNECTED" not in net["stdout"]
    assert _hashes(root) == original


def test_mode_a_characterization_impact_and_12_step_validation(client, make_project):
    root = _phase3_project(make_project, "phase3-mode-a")
    original = _hashes(root)
    project_id = import_local(client, root, name="phase3-mode-a")["project_id"]

    counts = client.post(f"/api/v1/detection/projects/{project_id}/run").json()
    findings = _findings(client, project_id)
    types = {f["detection_type"] for f in findings}
    assert {"dead_code", "dead_wait", "unused_import", "self_assignment", "unreachable_code"} <= types
    assert counts["total"] == len(findings)

    unused = next(
        f for f in findings if f["detection_type"] == "unused_import" and "os" in f["explanation"]
    )
    created = client.post(
        f"/api/v1/patches/?project_id={project_id}&mode=A&finding_id={unused['public_id']}"
    )
    assert created.status_code == 202, created.text
    patch = created.json()
    patch_id = patch["public_id"]

    assert patch["status"] == "pending"
    assert patch["mode"] == "A"
    assert patch["finding_id"] == unused["id"]
    assert "import os" in patch["diff"]
    assert patch["changes"] and patch["changes"][0]["path"] == "app/main.py"
    assert isinstance(patch["risk_score"], int) and 0 <= patch["risk_score"] <= 100
    assert patch["risk_classification"] == (
        "low" if patch["risk_score"] < 30 else "medium" if patch["risk_score"] < 60 else "high"
    )

    # 5-factor risk score.
    factors = patch["risk_factors"]
    assert set(factors) == {
        "change_scope",
        "dependency_exposure",
        "behavioral_uncertainty",
        "test_coverage_gap",
        "security_data_sensitivity",
    }
    for factor in factors.values():
        assert 0 <= factor["value"] <= 100
        assert factor["weight"] > 0
        assert factor["rationale"]

    # 9 required impact-report elements.
    impact = patch["impact_report"]
    for key in (
        "change_description",
        "original_implementation",
        "proposed_implementation",
        "affected_components",
        "dependencies",
        "potential_breaking_changes",
        "risk_score",
        "required_tests",
        "approval",
    ):
        assert key in impact
    assert impact["original_implementation"] != impact["proposed_implementation"]

    # No existing tests -> characterization tests generated from gVisor baseline probe.
    char = patch["characterization_tests"]
    assert char["generated"] is True
    assert char["requires_approval"] is True
    assert char["path"] == "tests/test_characterization.py"
    assert char["baseline_probe"]["isolated"] is True
    assert char["baseline_probe"]["runtime"] == "gvisor"
    assert "def test_baseline_importability_preserved" in char["content"]

    # Validation runs the real 12-step pipeline inside gVisor.
    validation = client.post(f"/api/v1/validation/run/{project_id}/{patch_id}")
    assert validation.status_code == 200, validation.text
    report = validation.json()
    assert report["overall_passed"] is True, report["report"]
    assert report["runtime"] == "gvisor"
    assert report["isolated"] is True
    assert report["applied_in_sandbox"] is True
    assert len(report["steps"]) == 12
    assert all(step["passed"] for step in report["steps"])
    assert report["behavior_comparison"]["passed"] is True
    assert "gVisor" in report["report"] or "gvisor" in report["report"]

    # Original source untouched and no characterization test written to host.
    assert _hashes(root) == original
    assert not (root / "tests").exists()

    after = client.get(f"/api/v1/patches/{patch_id}").json()
    assert after["status"] == "validated"
    assert after["applied_in_sandbox"] is True
    assert len(after["validation_report"]["steps"]) == 12
    assert after["baseline_tests"]

    approved = client.post(
        f"/api/v1/approvals/{patch_id}",
        json={"decision": "approved", "decided_by": "pytest"},
    )
    assert approved.status_code == 200

    history = client.get("/api/v1/history/").json()["history"]
    entry = next(h for h in history if h["public_id"] == patch_id)
    assert entry["decision"] == "approved"
    assert entry["status"] == "validated"
    assert entry["project_public_id"] == project_id
    assert entry["diff"] == patch["diff"]
    assert len(entry["impact_report"]) > 0
    assert len(entry["validation_report"]["steps"]) == 12

    # Rejected patches can never be validated.
    second = client.post(
        f"/api/v1/patches/?project_id={project_id}&mode=A&finding_id={unused['public_id']}"
    ).json()
    reject = client.post(
        f"/api/v1/approvals/{second['public_id']}",
        json={"decision": "rejected", "decided_by": "pytest", "comments": "no"},
    )
    assert reject.status_code == 200
    blocked = client.post(f"/api/v1/validation/run/{project_id}/{second['public_id']}")
    assert blocked.status_code == 409
    assert _hashes(root) == original


def test_mode_b_structural_refactor_requires_approval_and_validates(client, make_project):
    root = _phase3_project(make_project, "phase3-mode-b")
    original = _hashes(root)
    project_id = import_local(client, root, name="phase3-mode-b")["project_id"]

    created = client.post(f"/api/v1/patches/?project_id={project_id}&mode=B")
    assert created.status_code == 202, created.text
    patch = created.json()
    assert patch["mode"] == "B"
    assert patch["approval_required"] is True
    assert patch["risk_score"] >= 30
    assert "structural_refactor" in patch["impact_report"]["approval"]["always_approve_tags"]

    paths = [change["path"] for change in patch["changes"]]
    assert "app/services/order_service.py" in paths
    extracted = next(p for p in paths if p.endswith("_extracted.py"))
    new_change = next(c for c in patch["changes"] if c["path"] == extracted)
    assert new_change["change_type"] == "create"
    assert new_change["original"] == ""
    assert "class OrderService" in new_change["proposed"]
    assert "def top_helper" in new_change["proposed"]
    original_change = next(c for c in patch["changes"] if c["path"] == "app/services/order_service.py")
    assert "from app.services.order_service_extracted import OrderService, top_helper" in original_change["proposed"]

    arch = patch["impact_report"]["proposed_architecture"]
    assert arch["format"] == "mermaid"
    assert "graph LR" in arch["diagram"]
    assert arch["extracted_module"] == extracted

    # Mode B is not statically provable -> generated characterization tests are required.
    assert patch["characterization_tests"]["generated"] is True

    validation = client.post(f"/api/v1/validation/run/{project_id}/{patch['public_id']}").json()
    assert validation["overall_passed"] is True, validation["report"]
    assert validation["runtime"] == "gvisor"
    assert validation["isolated"] is True
    assert len(validation["steps"]) == 12

    # Nothing was written to the original project (no extracted module, no tests).
    assert _hashes(root) == original
    assert not (root / extracted).exists()
    assert not (root / "tests").exists()


def test_dead_wait_only_provably_dead_is_auto_removable(client, make_project):
    root = make_project(
        {"app/__init__.py": "", "app/waits.py": WAITS_PY, "requirements.txt": ""},
        name="phase3-waits",
    )
    original = _hashes(root)
    project_id = import_local(client, root, name="phase3-waits")["project_id"]
    client.post(f"/api/v1/detection/projects/{project_id}/run")
    waits = [f for f in _findings(client, project_id) if f["detection_type"] == "dead_wait"]
    by_class = {w["classification"]: w for w in waits}
    assert set(by_class) == {"provably_dead", "suspicious", "protective"}

    for cls in ("suspicious", "protective"):
        res = client.post(
            f"/api/v1/patches/?project_id={project_id}&mode=A&finding_id={by_class[cls]['public_id']}"
        )
        assert res.status_code == 400
        assert "not eligible" in res.json()["detail"]

    dead = by_class["provably_dead"]
    created = client.post(
        f"/api/v1/patches/?project_id={project_id}&mode=A&finding_id={dead['public_id']}"
    )
    assert created.status_code == 202, created.text
    patch = created.json()
    assert "-    time.sleep(2)" in patch["diff"]
    assert "def dead_fn" in patch["proposed_implementation"]

    validation = client.post(f"/api/v1/validation/run/{project_id}/{patch['public_id']}").json()
    assert validation["overall_passed"] is True, validation["report"]
    assert validation["runtime"] == "gvisor"
    assert any("timing-sensitive" in s["name"] for s in validation["steps"])
    repeated = next(s for s in validation["steps"] if "timing-sensitive" in s["name"])
    assert repeated["passed"] is True
    assert "Repeated" in repeated["detail"]
    assert _hashes(root) == original


def test_validation_fails_closed_when_isolated_runtime_disabled(client, make_project, monkeypatch):
    from app.core.config import settings

    root = _phase3_project(make_project, "phase3-failclosed")
    project_id = import_local(client, root, name="phase3-failclosed")["project_id"]
    client.post(f"/api/v1/detection/projects/{project_id}/run")
    unused = next(
        f for f in _findings(client, project_id)
        if f["detection_type"] == "unused_import" and "os" in f["explanation"]
    )
    patch = client.post(
        f"/api/v1/patches/?project_id={project_id}&mode=A&finding_id={unused['public_id']}"
    ).json()
    original = _hashes(root)

    monkeypatch.setattr(settings, "SANDBOX_RUNTIME", "local")
    status = client.get("/api/v1/sandbox/status").json()
    assert status["isolated"] is False
    assert status["runtime"] == "local"

    report = client.post(f"/api/v1/validation/run/{project_id}/{patch['public_id']}").json()
    assert report["overall_passed"] is False
    assert report["isolated"] is False
    assert len(report["steps"]) == 12
    failed = [s["name"] for s in report["steps"] if not s["passed"]]
    assert any("syntax" in name for name in failed)
    assert any("Compare behavior" in name for name in failed)
    assert any("validation report" in name.lower() for name in failed) or report["overall_passed"] is False

    after = client.get(f"/api/v1/patches/{patch['public_id']}").json()
    assert after["status"] == "validation_failed"
    assert _hashes(root) == original
