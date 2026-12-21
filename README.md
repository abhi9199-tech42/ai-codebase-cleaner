# AI Codebase Cleaner

An AI-assisted codebase analysis, dead-code/dead-wait detection, and sandboxed refactoring platform with an interactive Next.js frontend and a FastAPI backend.

## Architecture

- **`backend/`** — FastAPI REST API, SQLAlchemy + Alembic migrations (SQLite for local dev, PostgreSQL for production), Celery + Redis for background tasks, and gVisor (`runsc`) isolated sandbox execution for 12-step patch validation.
- **`frontend/`** — Next.js 14 (App Router), TypeScript, Tailwind CSS, Framer Motion, and ReactFlow.

### Frontend Routes

| Route | Purpose |
| --- | --- |
| `/` | Dashboard overview |
| `/opportunities` | Refactoring & cleanup opportunities |
| `/dead-wait` | Dead-wait & blocking-call analysis |
| `/graph` | Interactive dependency & architecture graph |
| `/impact` | Change impact analysis |
| `/sandbox` | Isolated sandbox validation status & runner |
| `/history` | Patch & approval history |
| `/health` | System & service health |

## Quick Start

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

> **Note:** `backend/.env` and `backend/secrets/` are gitignored. For Docker Compose with PostgreSQL and Redis, create `backend/secrets/postgres_password.txt` and `backend/secrets/redis_password.txt` before running `docker compose up`.

### 2. Frontend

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

## License

Licensed under the [Apache License, Version 2.0](./LICENSE).
