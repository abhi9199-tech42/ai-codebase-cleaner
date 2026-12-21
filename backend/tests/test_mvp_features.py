"""Regression tests for backend fixes: scanning/detection/scoring/patches."""

from __future__ import annotations

from conftest import import_local

SAMPLE_MAIN = '''from fastapi import FastAPI
import time

app = FastAPI()

@app.get("/ping")
def ping():
    return {"ok": True}
'''

SAMPLE_SERVICE = '''import time

def unused_helper():
    time.sleep(3)
    return True

def busy_wait(flag):
    if flag:
        time.sleep(1)
    return flag

def shared_state():
    global counter
    counter += 1
    return counter
'''


def _sample(make_project):
    return make_project(
        {
            "app/__init__.py": "",
            "app/main.py": SAMPLE_MAIN,
            "app/services/jobs.py": SAMPLE_SERVICE,
            "requirements.txt": "fastapi\n",
        },
        name="mvp-sample",
    )


def test_detection_rescan_is_idempotent_and_scoring_uses_evidence(client, make_project):
    root = _sample(make_project)
    body = import_local(client, root, name="detect-score-demo")
    project_id = body["project_id"]
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    internal_id = detail["id"]

    # Before detection runs, efficiency evidence is unavailable (never fake 100).
    pre = client.post(
        f"/api/v1/scoring/projects/{project_id}/components/project/{internal_id}",
        json={},
    )
    assert pre.status_code == 200
    pre_score = pre.json()
    assert pre_score["code_efficiency"] is None
    assert pre_score["evidence_missing"]["code_efficiency"] is True

    first = client.post(f"/api/v1/detection/projects/{project_id}/run").json()
    second = client.post(f"/api/v1/detection/projects/{project_id}/run").json()
    assert first == second
    assert first["total"] >= 1

    findings = client.get(f"/api/v1/detection/projects/{project_id}/findings").json()
    assert findings["total"] == first["total"]
    dead_waits = [f for f in findings["findings"] if f["detection_type"] == "dead_wait"]
    assert dead_waits, "expected time.sleep dead-wait finding"
    assert {w["classification"] for w in dead_waits} == {"needs_human_review"}
    assert all("human review" in w["explanation"].lower() for w in dead_waits)

    scored = client.post(
        f"/api/v1/scoring/projects/{project_id}/components/project/{internal_id}",
        json={},
    ).json()
    for key in (
        "endpoint_health",
        "code_similarity",
        "execution_flexibility",
        "code_efficiency",
    ):
        assert isinstance(scored[key], int) and 0 <= scored[key] <= 100
        assert scored["evidence_missing"][key] is False
    assert isinstance(scored["overall_score"], (int, float))


def test_patch_approval_validation_history_flow(client, make_project):
    root = _sample(make_project)
    project_id = import_local(client, root, name="flow-demo")["project_id"]

    created = client.post(
        f"/api/v1/patches/?project_id={project_id}&mode=A&description=remove%20unused"
    )
    assert created.status_code in (200, 201, 202), created.text
    patch = created.json()
    assert patch["public_id"]
    assert patch["status"] == "pending"
    assert patch["risk_score"] is not None
    patch_public_id = patch["public_id"]

    approved = client.post(
        f"/api/v1/approvals/{patch_public_id}",
        json={"decision": "approved", "decided_by": "pytest"},
    )
    assert approved.status_code == 200
    assert approved.json()["decision"] == "approved"

    detail = client.get(f"/api/v1/patches/{patch_public_id}").json()
    assert detail["status"] == "approved"
    assert detail["approved_at"] is not None

    validation = client.post(f"/api/v1/validation/run/{project_id}/{patch_public_id}")
    assert validation.status_code == 200
    report = validation.json()
    assert report["overall_passed"] is True
    assert len(report["steps"]) == 12

    after_validation = client.get(f"/api/v1/patches/{patch_public_id}").json()
    assert after_validation["status"] == "validated"

    history = client.get("/api/v1/history/").json()
    entry = next(h for h in history["history"] if h["public_id"] == patch_public_id)
    assert entry["decision"] == "approved"
    assert entry["status"] == "validated"
    assert entry["project_public_id"] == project_id


def test_health_endpoint_metadata(client):
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["version"]
    assert body["api_version"] == "v1"
    assert body["environment"]
