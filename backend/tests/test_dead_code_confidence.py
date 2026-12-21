"""Dead-code confidence must never be high for dynamically reachable code.

Decorated functions, pytest tests/fixtures and names referenced from string
literals may be called indirectly (decorators, test collection, getattr/plugin
registries), so they must be reported with reduced confidence instead of high.
"""

from __future__ import annotations

from conftest import import_local


def _dead_code_findings(client, project_id: str) -> dict[str, dict]:
    client.post(f"/api/v1/detection/projects/{project_id}/run")
    findings = client.get(f"/api/v1/detection/projects/{project_id}/findings").json()["findings"]
    out: dict[str, dict] = {}
    for finding in findings:
        if finding["detection_type"] != "dead_code":
            continue
        name = (finding.get("evidence") or {}).get("name")
        if name:
            out[name] = finding
    return out


def test_decorated_function_is_never_high_confidence(client, make_project):
    root = make_project(
        {
            "app/__init__.py": "",
            "app/handlers.py": (
                "def register(fn):\n"
                "    return fn\n"
                "\n"
                "@register\n"
                "def decorated_handler():\n"
                "    return 1\n"
            ),
            "requirements.txt": "",
        },
        name="deadcode-decorated",
    )
    project_id = import_local(client, root, name="deadcode-decorated")["project_id"]

    findings = _dead_code_findings(client, project_id)
    assert "decorated_handler" in findings
    assert findings["decorated_handler"]["confidence"] != "high"


def test_pytest_test_and_fixture_are_never_high_confidence(client, make_project):
    root = make_project(
        {
            "app/__init__.py": "",
            "tests/__init__.py": "",
            "tests/test_sample.py": (
                "import pytest\n"
                "\n"
                "@pytest.fixture\n"
                "def sample_fixture():\n"
                "    return 42\n"
                "\n"
                "def test_uses_fixture(sample_fixture):\n"
                "    assert True\n"
            ),
            "requirements.txt": "",
        },
        name="deadcode-pytest",
    )
    project_id = import_local(client, root, name="deadcode-pytest")["project_id"]

    findings = _dead_code_findings(client, project_id)
    assert "test_uses_fixture" in findings
    assert findings["test_uses_fixture"]["confidence"] != "high"
    assert "sample_fixture" in findings
    assert findings["sample_fixture"]["confidence"] != "high"


def test_name_in_string_literal_is_never_high_confidence(client, make_project):
    root = make_project(
        {
            "app/__init__.py": "",
            "app/registry.py": (
                "def worker():\n"
                "    return 1\n"
                "\n"
                "def plain_dead():\n"
                "    return 2\n"
                "\n"
                'REGISTRY = ["worker"]\n'
            ),
            "requirements.txt": "",
        },
        name="deadcode-string-ref",
    )
    project_id = import_local(client, root, name="deadcode-string-ref")["project_id"]

    findings = _dead_code_findings(client, project_id)
    assert "worker" in findings
    assert findings["worker"]["confidence"] != "high"
    # Control: a function not referenced anywhere stays high confidence.
    assert "plain_dead" in findings
    assert findings["plain_dead"]["confidence"] == "high"
