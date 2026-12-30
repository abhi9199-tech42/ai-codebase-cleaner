# AI Codebase Cleaner

An AI-assisted codebase analysis, dead-code/dead-wait detection, and sandboxed refactoring platform with an interactive Next.js frontend and a FastAPI + Celery backend.

## Architecture

```mermaid
flowchart LR
    U["Developer / Browser"] -->|"http://localhost:3000"| FE["Next.js 14 Frontend"]
    FE -->|"REST API (X-API-Key)"| BE["FastAPI Backend (:8001 / :8000)"]
    BE -->|"Metadata, Findings, Patches"| DB[("PostgreSQL / SQLite")]
    BE -->|"Async Tasks"| RD[("Redis")]
    RD --> WK["Celery Worker"]
    BE -->|"12-Step Isolated Validation"| SB["gVisor (runsc) Sandbox"]
    BE -->|"Open in Editor"| ED["Local Code Editor"]
```

### How It Works

1. **Project Ingestion & Dependency Graph:** Imports a local Python/multi-language repository into isolated storage, parses ASTs, extracts symbols and call/import relationships, and builds an interactive dependency graph (`/graph`) with file search and an in-page code viewer.
2. **Detection Engine:** Scans for dead code (unused functions, classes, imports, unreachable code), dead waits (`time.sleep` / blocking calls classified as `provably_dead`, `suspicious`, or `protective`), and micro-fix opportunities (`/opportunities`, `/dead-wait`).
3. **Patch Proposals & Approval Gate:** Generates Mode A (safe micro-fixes) and Mode B (structural refactors) with risk scoring and diff previews. Changes are tracked in Change History (`/history`) with **Approve / Reject**, **Validate**, and **Validate All** actions.
4. **12-Step gVisor Sandbox Validation:** Applies proposed patches only to a disposable copy inside an offline (`network=none`, rootless `ptrace`) gVisor sandbox, running syntax checks, static analysis, unit/integration tests, build checks, and observable-behavior comparison before any change is accepted.

### Frontend Routes

| Route | Purpose |
| --- | --- |
| `/` | Dashboard overview & project import |
| `/opportunities` | Refactoring & cleanup opportunities (with file paths) |
| `/dead-wait` | Dead-wait & blocking-call analysis |
| `/graph` | Interactive dependency graph, file search & code viewer |
| `/impact` | Change impact analysis |
| `/sandbox` | Isolated sandbox validation status & runner |
| `/history` | Patch & approval history, bulk **Validate All** |
| `/health` | System & service health |

## Quick Start

### Option A: Docker Compose (Recommended)

Ensure `backend/.env`, `backend/secrets/postgres_password.txt`, and `backend/secrets/redis_password.txt` exist, then run from the repo root:

```bash
docker compose up --build -d
```

- **Frontend:** `http://localhost:3000`
- **Backend API:** `http://localhost:8001/api/v1`

### Option B: Local Development

#### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

#### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

## Testing & Verification

### Backend

```bash
cd backend
.venv/bin/pytest tests/
```

> **Note:** Sandbox validation tests in `tests/test_phase3.py` require gVisor (`runsc`) with host user-namespace/ptrace support.

### Frontend

```bash
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

## Real-World Detection Results

Tested on 4 public Python repositories using the `/api/v1/projects/import` + `/api/v1/detection/projects/{project_id}/run` pipeline:

| Repository | Dead Code | Dead Wait | Micro-Fix | Total Findings |
| --- | ---: | ---: | ---: | ---: |
| [dynamohuang/amazon-scrapy](https://github.com/dynamohuang/amazon-scrapy) | 20 | 0 | 6 | 26 |
| [AIFSH/ComfyUI-Hallo](https://github.com/AIFSH/ComfyUI-Hallo) | 19 | 0 | 2 | 21 |
| [quantrancse/epub-translator](https://github.com/quantrancse/epub-translator) | 0 | 0 | 1 | 1 |
| [google-research/sparf](https://github.com/google-research/sparf) | 100 | 0 | 124 | 224 |

## Documentation

- [PRD.md](./PRD.md) — Product Requirements Document
- [BUILD_PLAN.md](./BUILD_PLAN.md) — Build Plan
- [TEST_PLAN.md](./TEST_PLAN.md) — Test Plan
- [THREAT-MODEL.md](./THREAT-MODEL.md) — Threat Model & Security Remediation
- [backend/README.md](./backend/README.md) — Backend-specific setup & configuration
