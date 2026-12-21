"""TEST_PLAN Level L1 — Phase 1: Code Understanding (L1-T1 … L1-T11)."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from app.services.dependency_extractor import extract_dependencies
from app.services.framework_detector import detect_framework
from app.services.parser import parse_python
from app.services.scanner import is_test_file, scan_project

from conftest import import_local

FASTAPI_MAIN = '''from fastapi import FastAPI
import time

app = FastAPI()

@app.get("/users")
def list_users():
    time.sleep(1)
    return []

@app.post("/orders")
async def create_order(quantity: int):
    if quantity <= 0:
        return {"error": "invalid"}
    return {"ok": True}
'''

ORDER_SERVICE = '''import time

class OrderService:
    def __init__(self):
        self.orders = []

    def create(self, order):
        self.orders.append(order)
        return order

    def unused_helper(self):
        time.sleep(2)
        return len(self.orders)
'''


def _sha256_tree(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _fastapi_project(make_project) -> Path:
    return make_project(
        {
            "app/__init__.py": "",
            "app/main.py": FASTAPI_MAIN,
            "app/services/order_service.py": ORDER_SERVICE,
            "requirements.txt": "fastapi==0.115.0\nuvicorn>=0.20\n# comment\n",
            "README.md": "# Demo\n",
            "frontend/app.js": "console.log('hi');\n",
            "__pycache__/junk.py": "raise SystemExit('must be ignored')\n",
            ".git/secret.py": "raise SystemExit('must be ignored')\n",
            "stale.pyc": "binary-ish",
        },
        name="fastapi-demo",
    )


# L1-T1 (local, ZIP, Git) ----------------------------------------------------
def test_import_local_project_and_pipeline(client, make_project):
    root = _fastapi_project(make_project)
    body = import_local(client, root, name="fastapi-demo")

    assert body["status"] == "analyzed"
    project_id = body["project_id"]

    detail = client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["framework"] == "fastapi"
    assert detail["total_files"] == 6
    assert detail["baseline_snapshot_id"] is not None

    files = client.get(f"/api/v1/projects/{project_id}/files").json()
    paths = {f["path"] for f in files["files"]}
    assert "app/main.py" in paths
    assert "app/services/order_service.py" in paths
    assert "__pycache__/junk.py" not in paths
    assert ".git/secret.py" not in paths
    assert "stale.pyc" not in paths

    symbols = client.get(f"/api/v1/projects/{project_id}/symbols").json()
    endpoint_paths = {s["route_path"] for s in symbols["symbols"] if s["symbol_type"] == "api_endpoint"}
    assert {"/users", "/orders"} <= endpoint_paths


def test_detect_language_and_out_of_mvp_flags(client, make_project):
    root = _fastapi_project(make_project)
    project_id = import_local(client, root, name="mixed-lang")["project_id"]
    files = client.get(f"/api/v1/projects/{project_id}/files").json()["files"]
    by_path = {f["path"]: f for f in files}
    assert by_path["app/main.py"]["is_python"] is True
    assert by_path["frontend/app.js"]["is_python"] is False
    assert by_path["frontend/app.js"]["language"] == "javascript"
    assert by_path["README.md"]["is_python"] is False


def test_import_zip(client, tmp_path):
    source = tmp_path / "zip-src"
    source.mkdir()
    (source / "app.py").write_text(
        "from flask import Flask\napp = Flask(__name__)\n\n@app.route('/ping')\ndef ping():\n    return 'pong'\n",
        encoding="utf-8",
    )
    archive = tmp_path / "zipped.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(source / "app.py", arcname="app.py")

    response = client.post(
        "/api/v1/projects/import",
        json={"source_type": "zip", "name": "zip-flask", "zip_file_path": str(archive)},
    )
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "analyzed"
    detail = client.get(f"/api/v1/projects/{body['project_id']}").json()
    assert detail["framework"] == "flask"

    files = client.get(f"/api/v1/projects/{body['project_id']}/files").json()["files"]
    assert any(f["path"].endswith("app.py") for f in files)


@pytest.mark.skipif(shutil.which("git") is None, reason="git CLI not installed")
def test_import_git_repository(client, tmp_path):
    repo = tmp_path / "git-src"
    repo.mkdir()
    (repo / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.email=test@example.com",
            "-c",
            "user.name=Tester",
            "commit",
            "-q",
            "-m",
            "initial",
        ],
        cwd=repo,
        check=True,
    )
    response = client.post(
        "/api/v1/projects/import",
        json={"source_type": "git", "name": "git-demo", "source_url": str(repo)},
    )
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "analyzed"
    detail = client.get(f"/api/v1/projects/{body['project_id']}").json()
    assert detail["framework"] == "fastapi"


# L1-T3 framework detection --------------------------------------------------
@pytest.mark.parametrize(
    "expected, files",
    [
        ("fastapi", [("main.py", "from fastapi import FastAPI\napp = FastAPI()\n")]),
        ("flask", [("app.py", "from flask import Flask\napp = Flask(__name__)\n")]),
        ("django", [("urls.py", "from django.urls import path\nurlpatterns = []\n")]),
        ("none", [("main.py", "def add(a, b):\n    return a + b\n")]),
    ],
)
def test_framework_detection(expected, files):
    assert detect_framework(files).framework == expected


# L1-T4 scanner ignores non-source artefacts --------------------------------
def test_scanner_ignores_cache_git_and_pyc(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "core.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "core.cpython-314.pyc").write_bytes(b"0")
    (tmp_path / "old.pyc").write_bytes(b"0")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

    scanned = scan_project(str(tmp_path))
    assert [f.path for f in scanned] == ["pkg/core.py"]
    assert scanned[0].is_python is True


# L1-T5 entry point detection ------------------------------------------------
def test_entry_point_detection(tmp_path):
    for name in ("main.py", "app.py", "manage.py", "wsgi.py", "asgi.py"):
        (tmp_path / name).write_text("pass\n", encoding="utf-8")
    (tmp_path / "helper.py").write_text("pass\n", encoding="utf-8")
    scanned = scan_project(str(tmp_path))
    flags = {f.path: f.is_entry_point for f in scanned}
    assert all(flags[name] for name in ("main.py", "app.py", "manage.py", "wsgi.py", "asgi.py"))
    assert flags["helper.py"] is False


# L1-T6 API route detection --------------------------------------------------
def test_fastapi_route_detection():
    result = parse_python(FASTAPI_MAIN, "app/main.py")
    endpoints = {(s.http_method, s.route_path, s.name) for s in result.api_endpoints}
    assert ("GET", "/users", "list_users") in endpoints
    assert ("POST", "/orders", "create_order") in endpoints


def test_flask_route_detection_and_methods():
    source = '''from flask import Flask
app = Flask(__name__)

@app.route("/items", methods=["POST"])
def create_item():
    return {}

@app.route("/health")
def health():
    return "ok"
'''
    result = parse_python(source, "app.py")
    endpoints = {(s.http_method, s.route_path) for s in result.api_endpoints}
    assert ("POST", "/items") in endpoints
    assert ("GET", "/health") in endpoints


def test_django_urlpatterns_detection():
    source = '''from django.urls import path
from . import views

urlpatterns = [
    path("admin/", views.admin_view),
    path("items/<int:pk>/", views.item_detail),
]
'''
    result = parse_python(source, "urls.py")
    routes = {s.route_path for s in result.api_endpoints}
    assert routes == {"admin/", "items/<int:pk>/"}


# L1-T7 dependency extraction ------------------------------------------------
def test_dependency_extraction(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "fastapi==0.115.0\nuvicorn[standard]>=0.20  # server\n-r other.txt\n", encoding="utf-8"
    )
    (tmp_path / "setup.py").write_text(
        "from setuptools import setup\nsetup(name='x', install_requires=['requests>=2'])\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["httpx>=0.27", "pydantic>=2"]\n',
        encoding="utf-8",
    )
    (tmp_path / "Pipfile").write_text(
        '[packages]\nflask = "*"\n[dev-packages]\npytest = "*"\n', encoding="utf-8"
    )

    result = extract_dependencies(str(tmp_path))
    deps = {d.lower() for d in result.all_dependencies}
    assert {"fastapi", "uvicorn", "requests", "httpx", "pydantic", "flask", "pytest"} <= deps
    assert set(result.files_found) == {"requirements.txt", "setup.py", "pyproject.toml", "Pipfile"}


# L1-T8 function/class discovery ---------------------------------------------
def test_parser_discovers_functions_classes_methods_and_complexity():
    source = '''class Service:
    def run(self, value):
        if value > 0 and value < 10:
            return value
        return 0

def helper(a, b):
    return a + b
'''
    result = parse_python(source, "service.py")
    kinds = {(s.symbol_type, s.name) for s in result.symbols}
    assert ("class", "Service") in kinds
    assert ("method", "run") in kinds
    assert ("function", "helper") in kinds
    run = next(s for s in result.symbols if s.name == "run")
    assert run.cyclomatic_complexity is not None and run.cyclomatic_complexity >= 3


# L1-T9 test discovery -------------------------------------------------------
def test_test_file_discovery(tmp_path):
    for rel, expected in [
        ("tests/test_api.py", True),
        ("tests/helpers.py", True),
        ("pkg/test_utils.py", True),
        ("pkg/utils_test.py", True),
        ("pkg/utils.py", False),
    ]:
        assert is_test_file(rel) is expected

    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_api.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (root / "service.py").write_text("def ok():\n    return True\n", encoding="utf-8")
    scanned = scan_project(str(root))
    tests = {f.path for f in scanned if f.is_test}
    assert tests == {"tests/test_api.py"}


# L1-T10 baseline snapshot ---------------------------------------------------
def test_baseline_snapshot_is_complete_and_intact(client, make_project):
    root = _fastapi_project(make_project)
    project_id = import_local(client, root, name="snapshot-demo")["project_id"]

    snapshot = client.get(f"/api/v1/analysis/projects/{project_id}/snapshot")
    assert snapshot.status_code == 200
    payload = snapshot.json()
    assert payload["is_immutable"] is True
    assert "app/main.py" in payload["file_hashes"]

    verify = client.post(f"/api/v1/analysis/projects/{project_id}/snapshot/verify")
    assert verify.status_code == 200
    assert verify.json()["intact"] is True


# L1-T11 source immutability -------------------------------------------------
def test_original_source_is_never_modified(client, make_project):
    root = _fastapi_project(make_project)
    before = _sha256_tree(root)

    project_id = import_local(client, root, name="immutability-demo")["project_id"]
    client.post(f"/api/v1/detection/projects/{project_id}/run")
    client.post(f"/api/v1/analysis/projects/{project_id}/snapshot/verify")

    after = _sha256_tree(root)
    assert before == after
