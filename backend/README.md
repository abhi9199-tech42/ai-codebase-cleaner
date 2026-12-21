# AI Codebase Cleaner — Backend

FastAPI + SQLAlchemy backend for the **AI Codebase Cleaner & Intelligent Architecture Optimizer**.
MVP language scope: **Python** (FastAPI / Flask / Django detection). The original source tree is
never modified — it is copied into isolated storage and fingerprinted with immutable SHA-256 baseline
snapshots.

## Quick start

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Development server (SQLite by default)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: http://localhost:8000/docs
- Health: `GET /health` and `GET /api/v1/health`
- API index: `GET /api/v1`

The default database is `sqlite:///./ai_codebase_cleaner.db` (created automatically on startup).

## Configuration

Settings are read from environment variables / `.env` (`app/core/config.py`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./ai_codebase_cleaner.db` | SQLAlchemy URL (use `postgresql+psycopg://...` in production) |
| `PROJECTS_STORAGE_DIR` | `./data/projects` | Isolated copies of imported projects |
| `SNAPSHOTS_DIR` | `./data/snapshots` | Snapshot storage |
| `WORKTREES_DIR` | `./data/worktrees` | Isolated worktrees for future modification phases |
| `FRONTEND_URL` | `http://localhost:3000` | CORS origin |
| `APP_VERSION`, `ENVIRONMENT` | `1.0.0`, `development` | Reported by health endpoints |

## API overview (`/api/v1`)

| Area | Routes |
| --- | --- |
| Projects | `POST /projects/import`, `GET /projects/`, `GET /projects/{id}`, `GET /projects/{id}/files`, `GET /projects/{id}/symbols` |
| Analysis | `GET /analysis/projects/{id}/snapshot`, `POST /analysis/projects/{id}/snapshot/verify`, `POST /analysis/projects/{id}/reanalyze` |
| Graph | `GET /graph/projects/{id}` (flat `nodes` + `edges`) |
| Detection | `POST /detection/projects/{id}/run`, `GET /detection/projects/{id}/findings` |
| Scoring | `POST /scoring/projects/{id}/components/{type}/{component_id}`, `GET /scoring/projects/{id}/scores` |
| Patches | `POST /patches/?project_id=&mode=A|B&description=&finding_id=&file_id=`, `GET /patches/`, `GET /patches/{public_id}` |
| Approvals | `POST /approvals/{patch_public_id}` (`{"decision": "approved|rejected", "decided_by": "..."}`) |
| Validation | `POST /validation/run/{project_id}/{patch_public_id}` (real 12-step gVisor pipeline with before/after behaviour comparison) |
| Delivery | `POST /delivery/branch/{project_id}` |
| Sandbox | `GET /sandbox/status`, `POST /sandbox/run` (`{"command": ["/bin/sh", "-c", "ls -la"], "project_id": "...", "require_isolated": true}` or legacy command list) |
| History | `GET /history/` (derived from patches + latest approval + validation status) |

Import request accepts `{"source_type": "local|zip|git|github", ...}` with `local_path`,
`zip_file_path`, or `source_url`. The response `project_id` is the public UUID used by every route.

## Phase 1 analysis pipeline

1. Acquire source into an isolated storage copy (Git clone / ZIP extract / directory copy).
2. Scan files (ignores `__pycache__`, `*.pyc`, `.git`, virtualenvs); flags Python vs out-of-MVP files, entry points, and test files (`test_*.py`, `*_test.py`, `tests/`).
3. Detect framework (FastAPI / Flask / Django / `none`) from imports and patterns.
4. Extract dependencies from `requirements.txt`, `setup.py`, `pyproject.toml`, `Pipfile` (read-only).
5. Parse Python with stdlib `ast` (optional radon/tree-sitter when installed): symbols, decorators, FastAPI/Flask routes, Django `urlpatterns`, cyclomatic complexity.
6. Build the dependency graph (nodes + confidence-labelled edges).
7. Persist an immutable baseline snapshot with per-file SHA-256 hashes.

## Scoring rules

Four independent 0–100 scores (higher = healthier), overall = weighted average (default 25% each):

- **Endpoint Health** — AST cyclomatic complexity.
- **Code Similarity** — normalized AST body duplication across functions.
- **Execution Flexibility** — module coupling (imports + global/nonlocal declarations).
- **Code Efficiency** — detection findings penalty (dead code / dead waits).

Missing evidence is returned as `null` with `evidence_missing[param] = true` — never as 100.
For example, Code Efficiency stays unavailable until detection has produced findings.

## Isolation sandbox (gVisor / runsc)

A real **gVisor `runsc`** runtime is bundled at `backend/bin/runsc` (plus `backend/bin/gvisor-bin/`
sidecars, gVisor release-20261214.0). `GET /sandbox/status` reports:

- `runtime=gvisor`, `isolated=true`, `platform=ptrace`, `network=none`, `rootless=true`
- restricted root filesystem: only `/usr`, `/lib`, `/lib64`, `/bin`, `/sbin`, `/etc` plus the
  disposable `/workspace` copy and the backend venv at `/venv`
- all sandbox writes go to an ephemeral overlay; host project files are never modified
- CPU/wall-clock timeouts, virtual-memory ulimit, no host `/tmp` visibility

Configuration (`app/core/config.py`, env overrides):

| Variable | Default | Purpose |
| --- | --- | --- |
| `SANDBOX_RUNTIME` | `auto` | `auto` / `gvisor` / `local` (dev fallback for non-modifying commands) |
| `SANDBOX_RUNSC_PATH` | auto-detect | Explicit `runsc` binary (`backend/bin/runsc`) |
| `SANDBOX_PLATFORM` | `ptrace` | gVisor platform |
| `SANDBOX_TIMEOUT_SECONDS` | `120` | Wall-clock limit per sandboxed command |
| `SANDBOX_MEMORY_MB` | `1024` | Virtual memory ulimit inside sandbox |
| `SANDBOX_CPU_SECONDS` | `60` | CPU time ulimit |
| `SANDBOX_PYTHON_VENV` | auto-detect | Venv mounted at `/venv` for Python/pytest |
| `SANDBOX_FLAKINESS_RUNS` | `10` | Repeated runs for timing-sensitive changes (max 50) |

Validation and patch application call the sandbox with `require_isolated=True` and **fail closed**
if gVisor is unavailable (`SANDBOX_RUNTIME=local` forces this failure). Even before isolation,
patches never touch the original project directory: validation copies the project into disposable
workspaces, applies the proposed changes only there, and deletes the workspaces afterwards.

## Phase 3 — AI refactoring

- **Mode A (micro-fix)** deterministic AST transformations: unused imports, self-assignments,
  provably unreachable statements, and finding-driven dead-code removal. Sleep/wait calls are
  always reported as `needs_human_review` and are never auto-removed; low-confidence dead-code
  findings are also rejected for automatic removal.
- **Mode B (structural refactor)** extracts top-level classes/functions into a new module and
  re-exports them from the original; always requires explicit developer approval.
- **Impact report** contains all 9 required elements plus the 5-factor weighted risk score
  (0–29 low, 30–59 medium, 60–100 high) and approval policy tags (`structural_refactor`,
  `public_api`, `database_schema`, `security_sensitive`, `authentication`,
  `externally_observable_behavior`).
- **Characterization tests**: for projects with no tests, a read-only baseline probe runs inside
  gVisor and a generated `tests/test_characterization.py` pins importability, public callable
  signatures, and constants; it is applied only inside the disposable validation workspace.
- **12-step validation pipeline** (`app/services/validation_service.py`): isolated baseline
  workspace, immutable snapshot verification, patch application with conflict checks, `compileall`,
  AST static analysis, unit tests (existing or characterization), integration tests, build checks,
  baseline-vs-patched behaviour probe, repeated timing-sensitive runs, benchmarks, persisted report.
- **Original source stays untouched**; patch application is confined to disposable gVisor
  workspaces and evidence is stored as JSON on the patch row.

## Database migrations

Alembic lives in `backend/alembic/` with the initial schema revision in `alembic/versions/`.

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
# New revision after model changes:
alembic revision --autogenerate -m "describe change"
```

Development startup also calls `Base.metadata.create_all`.

## Tests

```bash
cd backend
source .venv/bin/activate
python -m pytest tests -q
```

`tests/conftest.py` points the app at a disposable SQLite database and temporary storage, so tests
never touch the dev database. The suite covers TEST_PLAN Level L1 (import via local/ZIP/Git, language
& framework detection, scanning, entry points, routes, dependencies, symbols, snapshot integrity,
source immutability) plus regression tests for detection, scoring, patches, approvals, validation,
history and health metadata, plus `tests/test_phase3.py` covering gVisor isolation, Mode A/B
proposals, impact reports, characterization tests, fail-closed validation and all 12 steps.
