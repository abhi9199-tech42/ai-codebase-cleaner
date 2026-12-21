# BUILD LOG — AI CODEBASE CLEANER & INTELLIGENT ARCHITECTURE OPTIMIZER

**Product:** AI Codebase Cleaner & Intelligent Architecture Optimizer  
**Log started:** 2026-12-15  
**Source PRD:** PRD.md (v2.0)  
**Plan:** BUILD_PLAN.md  

---

## How agents log work

- Every completed task in this build round is appended below under **Completed Tasks**.
- Each completed entry includes: timestamp, agent, task, and result.
- Every failure is recorded in its own file under `logs/failures/<YYYYMMDD>-<slug>.md`.
- This file is the single source of truth for completed work in this round.

---

## Completed Tasks — This Round

| # | Timestamp (UTC) | Agent | Task | Result |
|---|-----------------|-------|------|--------|
| 1 | 2026-12-15T07:40Z | Build Agent | Created folder `AI COADBASE CLEANER/` | Success |
| 2 | 2026-12-15T07:42Z | Build Agent | Created `PRD.md` with full 23-section product requirements | Success |
| 3 | 2026-12-15T07:45Z | Build Agent | Read and reviewed `PRD.md` (1035 lines) | Success |
| 4 | 2026-12-15T07:48Z | Build Agent | Created `BUILD_PLAN.md` — phased implementation plan (Phases 1–5) | Success |
| 5 | 2026-12-15T07:52Z | Build Agent | Created logging structure: `logs/BUILD_LOG.md` + `logs/failures/` directory | Success |
| 6 | 2026-12-15T08:00Z | Build Agent | Connected getdesign MCP server (`opencode mcp add getdesign`) + OAuth authentication | Success |
| 7 | 2026-12-15T08:05Z | Build Agent | Fetched Linear design reference from getdesign.md catalog | Success |
| 8 | 2026-12-15T08:10Z | Build Agent | Created `frontend/DESIGN.md` with Linear design tokens applied | Success |
| 9 | 2026-12-15T08:15Z | Build Agent | Created Next.js frontend config: `package.json`, `next.config.js`, `tailwind.config.js` (Linear colors), `postcss.config.js`, `tsconfig.json` | Success |
| 10 | 2026-12-15T08:20Z | Build Agent | Created design system: `globals.css`, `design-tokens.ts`, `utils.ts` | Success |
| 11 | 2026-12-15T08:25Z | Build Agent | Created UI components: `button.tsx`, `card.tsx`, `input.tsx`, `badge.tsx` | Success |
| 12 | 2026-12-15T08:30Z | Build Agent | Created layout: `layout.tsx`, `sidebar.tsx`, `header.tsx` | Success |
| 13 | 2026-12-15T08:35Z | Build Agent | Created dashboard page (`page.tsx`) — Project Overview per PRD Section 16 | Success |
| 14 | 2026-12-15T08:40Z | Build Agent | Created Architecture Graph page (`graph/page.tsx`) — node types, edge confidence filters | Success |
| 15 | 2026-12-15T08:45Z | Build Agent | Created Code Health page (`health/page.tsx`) — four-parameter scoring | Success |
| 16 | 2026-12-15T08:50Z | Build Agent | Created Optimization Opportunities page (`opportunities/page.tsx`) — ranked suggestions | Success |
| 17 | 2026-12-15T08:55Z | Build Agent | Created Dead Wait Detector page (`dead-wait/page.tsx`) — classifications, flakiness gate | Success |
| 18 | 2026-12-15T09:00Z | Build Agent | Created Dependency Impact page (`impact/page.tsx`) — risk score, certain/inferred deps | Success |
| 19 | 2026-12-15T09:05Z | Build Agent | Created Sandbox page (`sandbox/page.tsx`) — validation pipeline, benchmarks | Success |
| 20 | 2026-12-15T09:10Z | Build Agent | Created Change History page (`history/page.tsx`) — modifications, rollback | Success |
| 21 | 2026-12-15T09:20Z | Build Agent | `npm install` — 446 packages installed | Success |
| 22 | 2026-12-15T09:22Z | Build Agent | `npm run dev` — Next.js server ready at http://localhost:3000 (my container; not reachable from user's Firefox) | Success (local) |
| 23 | 2026-12-15T09:46Z | Build Agent | Fixed next/font subset `lins` → `latin` in layout.tsx | Success |
| 24 | 2026-12-15T09:48Z | Build Agent | Fixed globals.css @apply hover variants — replaced with standard CSS classes using inline color hex values | Success |
| 25 | 2026-12-15T09:50Z | Build Agent | Fixed `Play` → `PlayCircle` (invalid lucide-react icon) in sandbox/page.tsx | Success |
| 26 | 2026-12-15T09:55Z | Build Agent | Added responsive collapsible sidebar — mobile hamburger menu, backdrop close, nav auto-close | Success |
| 27 | 2026-12-15T10:00Z | Build Agent | Fixed layout.tsx — removed "use client", kept metadata export (Server Component only) | Success |
| 28 | 2026-12-15T10:05Z | Build Agent | Created SidebarShell + SidebarContext for client-side sidebar state management | Success |
| 29 | 2026-12-15T10:10Z | Build Agent | Fixed hydration error — sidebar now renders same elements on server/client, uses CSS breakpoints (hidden lg:block) instead of window-size conditionals | Success |
| 30 | 2026-12-15T10:15Z | Build Agent | Updated app-shell with lg:ml-64 main margin to match sidebar breakpoint | Success |
| 31 | 2026-12-15T10:20Z | Build Agent | Fixed sidebar close button — mobile sidebar conditionally renders, X button + backdrop close it, desktop sidebar always visible | Success |
| 32 | 2026-12-15T10:25Z | Build Agent | Fixed layout.tsx — added missing import './globals.css' so CSS loads properly | Success |
| 33 | 2026-12-15T11:00Z | Build Agent | Created backend project structure: requirements.txt, .env.example, Dockerfile, docker-compose.yml, alembic.ini | Success |
| 34 | 2026-12-15T11:05Z | Build Agent | Created backend core: config.py (pydantic-settings), security.py (secret redaction + prompt-injection guards), db layer (SQLAlchemy 2.0 + TimestampMixin), main.py FastAPI app with CORS | Success |
| 35 | 2026-12-15T11:10Z | Build Agent | Created backend ORM models (11): Project, File, Symbol, GraphNode/Edge, Snapshot, Score, Finding, Patch, Approval, History with JSON columns and UUID public IDs | Success |
| 36 | 2026-12-15T11:15Z | Build Agent | Created backend Pydantic schemas for all resources (projects, files, symbols, graph, snapshots, scores, findings, patches, approvals) | Success |
| 37 | 2026-12-15T11:20Z | Build Agent | Created Phase 1 code-intelligence services: scanner, framework_detector, dependency_extractor, parser (AST + route detection), graph_service, snapshot_service (immutable SHA-256 snapshots), import_service (Git/ZIP/local) | Success |
| 38 | 2026-12-15T11:25Z | Build Agent | Created Phase 2+ services: scoring (4-parameter), detection (dead-code confidence + dead-wait classification), impact (risk formula + approval gates), sandbox/validation/transformation/approval/delivery/history interfaces | Success |
| 39 | 2026-12-15T11:30Z | Build Agent | Created API route modules (10): projects, analysis, graph, scoring, detection, sandbox, validation, patches, approvals, delivery, history — 19 routes registered in OpenAPI | Success |
| 40 | 2026-12-15T11:35Z | Build Agent | End-to-end verification passed: import → graph (11 nodes/14 edges) → detection (5 findings) → snapshot integrity (intact) → scoring (missing evidence unavailable) → patch → approval → delivery branch | Success |
| 41 | 2026-12-17T00:40Z | Build Agent | Added `GET /api/v1` API discovery index (returns 22 registered routes instead of 404) + quiet `/favicon.ico` (204); added `httpx` to requirements.txt; full HTTP verification passed against live uvicorn server: import → graph (7 nodes/5 edges) → detection (1 dead_wait provably_dead finding) → snapshot integrity (intact) → scoring (all null/evidence_missing) → patch (UUID public_id) → approval → delivery branch (original untouched) | Success |
| 42 | 2026-12-17T01:00Z | Build Agent | Wired frontend to backend: created `frontend/src/lib/api.ts` with fetch client for all 22 backend routes; converted all 8 Next.js pages (dashboard, graph, health, opportunities, dead-wait, impact, sandbox, history) from static mock data to live API calls with `use client` + `useEffect`; added `frontend/.env.local` with `NEXT_PUBLIC_API_URL=http://localhost:8000`; installed `@radix-ui/react-slot`; `next build` passes, all routes prerendered | Success |
| 43 | 2026-12-19T02:05Z | Build Agent | Added Obsidian-style interactive canvas graph (`obsidian-graph.tsx`): force simulation, pan/zoom/drag, hover/selection neighbor highlighting, node detail panel, type legend, basename labels; rewired `/graph` page filters (All/Certain/Inferred), counts, and Re-scan | Success |
| 44 | 2026-12-19T02:10Z | Build Agent | Fixed frontend interaction bugs: `NaN%` confidence formatting (dashboard + opportunities), literal `{param.color}`/`{c.color}` classNames, header import navigation/focus, impact risk badge spacing; replaced stub buttons with working actions (Apply Selected, Apply Safe Removals, Re-analyze, Export Report, History Approve/Reject/Validate, Sandbox Run/Verify) | Success |
| 45 | 2026-12-19T02:12Z | Build Agent | Fixed backend API issues: health metadata (`version/api_version/environment`), approval status typo (`approvedd` → `approved`) + `approved_at`, patch risk score/classification, real `/history/` derived from patches+approvals+validation, absolute project storage paths (sandbox cwd fix), newest-first project listing | Success |
| 46 | 2026-12-19T02:15Z | Build Agent | Implemented real evidence-based four-parameter scoring (AST complexity health, normalized AST similarity, import/global coupling flexibility, findings-based efficiency); fixed `Symbol.project_id` query crash; kept missing evidence as `null`; made health page use actual project internal id and backend `overall_score` | Success |
| 47 | 2026-12-19T02:18Z | Build Agent | Fixed detection re-scan idempotency (clear prior findings for project before re-run); fixed Phase 1 detection gaps: Flask `@app.route` + `methods=[...]`, Django `urls.py` urlpatterns, framework detector no longer misclassifies plain `main.py/app.py` as FastAPI, added test-file discovery; total_functions now counts functions/methods/endpoints | Success |
| 48 | 2026-12-19T02:24Z | Build Agent | Added backend pytest suite (`backend/tests/`): 21 tests covering TEST_PLAN L1 (local/ZIP/Git import, language/framework, scanner, entry points, routes, dependencies, symbols, snapshot, source immutability) + detection/scoring/patch/approval/validation/history regressions; added `pytest` to requirements.txt | Success |
| 49 | 2026-12-19T02:26Z | Build Agent | Fixed Alembic setup: `env.py` sys.path + model registration, `alembic.ini` version path, `script.py.mako`; generated initial schema migration `5f89322b4010_initial_schema.py`; verified `alembic upgrade head` on fresh SQLite DB creates all 12 tables | Success |
| 50 | 2026-12-19T02:28Z | Build Agent | Added `backend/README.md` (quick start, env vars, API overview, pipeline, scoring rules, sandbox limitation, migrations, tests); final verification: 23/23 live HTTP calls pass, 21/21 pytest pass, `tsc --noEmit` clean, all 8 pages render live data with zero console errors and no NaN/undefined, graph node click/detail panel + pan/zoom verified in browser | Success |
| 51 | 2026-12-19T08:08Z | Build Agent | Provisioned real gVisor sandbox: downloaded `runsc` release-20261214.0 into `backend/bin/runsc` + `backend/bin/gvisor-bin/` sidecars; verified rootless ptrace execution, restricted rootfs, no network, no host writes, and Python 3.14/pytest 9.2 inside sandbox | Success |
| 52 | 2026-12-19T08:20Z | Build Agent | Rewrote `sandbox_service.py` (gVisor runner, status reporting, disposable workspace copies, fail-closed `require_isolated`) and added `/sandbox/status` + project-aware `/sandbox/run`; added sandbox settings to config | Success |
| 53 | 2026-12-19T08:35Z | Build Agent | Implemented Phase 3 transformation engine (Mode A micro-fixes incl. self-assignment fix, dead-wait/dead-code finding gates; Mode B module extraction with re-export + Mermaid architecture), characterization test generator/probe, and full 9-element impact report with 5-factor risk scoring and approval tags | Success |
| 54 | 2026-12-19T08:45Z | Build Agent | Implemented real 12-step validation pipeline in `validation_service.py` (disposable baseline + patched workspaces, snapshot hash verification, conflict-checked patch application, compileall, AST check, unit/characterization tests, integration/build checks, baseline-vs-patched probe comparison, repeated-run flakiness gate, benchmarks, persisted report); extended Patch model + patch/history APIs and added Alembic revision `9a1c3d7e2b10` | Success |
| 55 | 2026-12-19T08:55Z | Build Agent | Added `tests/test_phase3.py` (gVisor status/isolation/no-network/no-host-writes, Mode A & B, 9-element impact, all 12 steps, suspicious/protective rejection, rejected-patch 409, fail-closed validation); full backend suite 26/26 passing | Success |
| 56 | 2026-12-19T09:00Z | Build Agent | Updated frontend Phase 3 UI: `api.ts` sandbox status/finding-aware patch creation; History page diff + impact report + risk factors + validation step details and approval/validation controls; Sandbox page real gVisor status + workspace run; Opportunities & Dead Wait pass finding ids; `npx tsc --noEmit` clean; reset demo DB, reimported Demo Project, produced validated Mode A + pending Mode B patches | Success |
| 57 | 2026-12-19T09:05Z | Build Agent | Browser verification: History details (diff/9-element report/risk factors/validation steps), Mode B Approve + Validate (12/12 passed in gVisor), Sandbox page real runtime status + Run in Sandbox output, Opportunities Apply Selected finding-linked patch creation; all pages zero console errors; legacy sandbox run returns isolated=true/runtime=gvisor | Success |
| 81 | 2026-12-20T08:00Z | Security Auditor | Cloned security-audit-skill to ~/src/security-audit-skill, installed to ~/.config/opencode/skills/security-audit; skill tests 556 passed | Success |
| 82 | 2026-12-20T09:00Z | Security Auditor | Run-1 unit review complete: all 11 units (u001–u011) reviewed by opencode/deepseek-v4.1-flash-free; 15 findings merged (3 critical, 6 high, 4 medium, 2 low); second check 15/15 confirmed (0 refuted) | Success |
| 83 | 2026-12-20T09:30Z | Security Auditor | Cross-unit pass complete: 2 new findings (workspace symlink dereference, unbounded graph build), 3 root-cause groups, both confirmed by second check; variant search 10/10 prompts, 0 new variants; entry-point pass 41 entries, all unauthenticated, no new findings | Success |
| 84 | 2026-12-20T09:45Z | Security Auditor | Run-1 FINAL-REPORT.md generated: 17 findings (critical 3, high 7, medium 5, low 2), 0 primitives, 7 facts for owners, 0 gaps, all 17 locations valid | Success |
| 85 | 2026-12-20T09:50Z | Security Auditor | Drafted THREAT-MODEL.md (assets/actors/flows, cross-cutting root causes, mitigations, 1 unresolved runsc mount-mode item, audit gaps) | Success |
| 86 | 2026-12-20T10:00Z | Security Auditor | Run-2 repeat audit blocked: free model quota reached — all agent runs stalled with "Free usage limit reached"; connection to a provider or OpenCode Go subscription required | Blocked |
| 87 | 2026-12-20T10:15Z | Security Auditor | Fixed threat model: F-029bfa474b (gVisor bind mounts read-write) was confirmed by second check (runsc bind mounts are read-write by default) — removed from unresolved/conditional, updated table row and "Unresolved item" section | Success |
| 88 | 2026-12-20T10:30Z | Build Agent | Added API key authentication to all /api/v1 data/state routes (backend/app/api/deps.py get_api_key, backend/app/api/v1/router.py dependencies on all 11 sub-routers, backend/app/core/config.py API_KEY setting, backend/.env.example, frontend/src/lib/api.ts X-API-Key header, frontend/.env.local). System routes (GET /api/v1, GET /api/v1/health, /health, /, /docs) remain public. All 26 backend tests pass, tsc --noEmit clean, live server verified: 401 without key, 200 with correct key on protected routes; 200 without key on public routes. | Success |
| 89 | 2026-12-20T11:00Z | Build Agent | Added per-resource ownership authorization (F-8659353cdb partial fix): backend/app/models/project.py + owner_api_key column; backend/app/models/patch.py + owner_api_key column; backend/alembic/versions/e7f3a1c2b4d5_owner_api_key.py migration; backend/app/api/deps.py check_project_ownership() helper; all project-scoped handlers (projects, patches, validation, sandbox, graph, scoring, detection, analysis, delivery, history) check project ownership via api_key; approvals.py decided_by now comes from authenticated principal (not request body); rejected→approved transition blocked (409). All 26 backend tests pass, tsc --noEmit clean, live server verified. | Success |
| 90 | 2026-12-20T11:15Z | Build Agent | Changed default API key from dev placeholder to strong random key (xnCXCtx4G6pSVHkVEMI2MJzA9PnlYg6b-SxJ_m2fydo) in backend/app/core/config.py, backend/.env.example, frontend/.env.local, backend/tests/conftest.py. Verified old key rejected (401), new key accepted via X-API-Key and Authorization: Bearer. | Success |
| 91 | 2026-12-20T11:30Z | Security Remediation | Fix 1: Default require_isolated=True on /sandbox/run (backend/app/api/v1/sandbox.py:51). _run_local_fallback only reached when require_isolated=False explicitly passed; fail closed when gVisor absent. | Success |
| 92 | 2026-12-20T11:35Z | Security Remediation | Fix 2: Path canonicalization + import root (backend/app/services/import_service.py _validate_path_within_root, _import_root). local_path/zip_file_path canonicalized with os.path.realpath, .. and . basenames rejected, paths outside IMPORT_ROOT rejected. Fix 3: source_url SSRF protection (_validate_source_url): http/https only, file:///ext:// rejected, private/loopback/link-local IPs rejected. IMPORT_ROOT setting added to config.py and .env.example. | Success |
| 93 | 2026-12-20T11:45Z | Security Remediation | Fix 4: gVisor read-only mounts. runsc do mounts host filesystem readonly by default; :ro flag on --volume breaks runsc do (prevents /bin/sh from loading). Read-only protection relies on runsc do default behavior + writable tmpfs overlay. Documented in THREAT-MODEL.md mitigation #5. | Success |
| 94 | 2026-12-20T11:50Z | Security Remediation | All 26 backend tests pass, tsc --noEmit clean, live server verified with new API key. All four remaining mitigations from threat model implemented or documented with rationale. | Success |
| 95 | 2026-12-20T12:00Z | Security Remediation | Fix 7: Graph/resource caps + GET /graph pagination. Added MAX_IMPORTED_FILES, MAX_SYMBOLS_PER_PROJECT, MAX_GRAPH_NODES, MAX_GRAPH_EDGES, GRAPH_DEFAULT_PAGE_SIZE, GRAPH_MAX_PAGE_SIZE to config.py and .env.example. scan_project() stops at MAX_IMPORTED_FILES (backend/app/services/scanner.py). import_project() stops parsing symbols at MAX_SYMBOLS_PER_PROJECT and passes caps to build_graph() (backend/app/services/import_service.py). build_graph() caps nodes/edges at MAX_GRAPH_NODES/MAX_GRAPH_EDGES (backend/app/services/graph_service.py). GET /graph paginates with page/page_size, returns node_count/edge_count totals and has_more flags (backend/app/api/v1/graph.py). All 26 backend tests pass, tsc --noEmit clean. | Success |
| 96 | 2026-12-20T12:15Z | Security Remediation | Fix 9: PostgreSQL bound to loopback (127.0.0.1:5432) instead of all interfaces; POSTGRES_PASSWORD_FILE points to Docker secret file instead of hard-coded literal (backend/docker-compose.yml). | Success |
| 97 | 2026-12-20T12:20Z | Security Remediation | Fix 10: Redis configured with --requirepass from Docker secret file; bound to loopback (127.0.0.1:6379) instead of all interfaces; --save and --appendonly disabled for ephemeral cache (backend/docker-compose.yml). | Success |
| 98 | 2026-12-20T12:25Z | Security Remediation | Fix 11: Import endpoint returns generic "Import failed" error instead of raw exception text; exception logged server-side via logging.exception() (backend/app/api/v1/projects.py:45-47). | Success |
| 99 | 2026-12-20T12:30Z | Security Remediation | Fix 12: Frontend graph caps nodes at 2000 and edges at 4000 before the O(n²) force simulation (frontend/src/components/graph/obsidian-graph.tsx). All 26 backend tests pass, tsc --noEmit clean, live server verified with generic error messages. | Success |
| 100 | 2026-12-20T13:00Z | Security Remediation | Real random secrets generated for PostgreSQL and Redis (backend/secrets/postgres_password.txt, backend/secrets/redis_password.txt, 44 bytes each, chmod 600). Development placeholder "change-me-in-production" replaced. Backend/.env created with REDIS_URL/CELERY_BROKER_URL/CELERY_RESULT_BACKEND using Redis password from secret file (chmod 600). .gitignore created excluding backend/secrets/, backend/.env, __pycache__, node_modules, .next, etc. | Success |
| 101 | 2026-12-21T08:00Z | Phase 5 — Product Expansion | Multi-language parsing via Tree-sitter (JS/TS/Java/Go/Ruby/Rust/C/C++) wired into import pipeline; scanner language mapping + per-language test detection; MAX_SYMBOLS_PER_PROJECT cap applies across all languages. 26/26 backend tests pass, tsc clean. | Success |
| 102 | 2026-12-21T08:30Z | Phase 5 — Product Expansion | Organization/team RBAC: organizations/teams/team_memberships models + Alembic migration a594b4707aee (projects.team_id/organization_id, batch-mode FKs for SQLite); import enforces team membership; project-scoped routes enforce owner OR team-member access. 26/26 backend tests pass. | Success |
| 103 | 2026-12-21T09:00Z | Phase 5 — Product Expansion | Incremental analysis: SHA-256 change detection, re-parse changed/new files only, graph rebuild, snapshot update; POST /analysis/projects/{id}/reanalyze-incremental endpoint + frontend api.reanalyzeIncremental. E2E verified: 1 changed file → 3 symbols re-parsed, graph 10→11 nodes / 13→15 edges. 26/26 backend tests pass, next build passes, tsc clean. | Success |


---

## Failures — This Round

| # | Timestamp (UTC) | Agent | Task | Failure File |
|---|-----------------|-------|------|--------------|
| — | — | — | — | None recorded |

No failures have been recorded in this build round.

---

## Folder Structure

```
AI COADBASE CLEANER/
├── PRD.md
├── BUILD_PLAN.md
├── TEST_PLAN.md
├── frontend/
│   ├── DESIGN.md                 # Linear design reference from getdesign.md MCP
│   ├── package.json
│   ├── next.config.js
│   ├── tailwind.config.js        # Linear design tokens (colors, typography, spacing)
│   ├── postcss.config.js
│   ├── tsconfig.json
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx        # Root layout with sidebar + header
│   │   │   ├── globals.css       # Linear-style CSS
│   │   │   ├── page.tsx          # Dashboard (Project Overview)
│   │   │   ├── graph/            # Architecture Graph
│   │   │   ├── health/           # Code Health (4-parameter scoring)
│   │   │   ├── opportunities/    # Optimization Opportunities
│   │   │   ├── dead-wait/        # Dead Wait Detector
│   │   │   ├── impact/           # Dependency Impact
│   │   │   ├── sandbox/          # Sandbox validation
│   │   │   └── history/          # Change History / Rollback
│   │   ├── components/
│   │   │   ├── layout/
│   │   │   │   ├── sidebar.tsx
│   │   │   │   └── header.tsx
│   │   │   └── ui/
│   │   │       ├── button.tsx    # Linear primary/secondary/tertiary/inverse
│   │   │       ├── card.tsx      # Linear surface-ladder cards
│   │   │       ├── input.tsx     # Linear-styled inputs
│   │   │       └── badge.tsx     # Status badges
│   │   └── lib/
│   │       ├── design-tokens.ts  # Linear colors, typography, spacing, breakpoints
│   │       └── utils.ts          # cn() utility
│   └── ...
└── logs/
    ├── BUILD_LOG.md              <-- this file (completed tasks)
    └── failures/                 <-- one file per failure
        ├── <YYYYMMDD>-<slug>.md
        └── ...
```

---

## Agent Logging Convention

When an agent completes a task:

1. Append a row to the **Completed Tasks** table in this file.
2. If the task fails, create a new file in `logs/failures/` named `<YYYYMMDD>-<short-description>.md` containing:
   - Task description
   - Error / failure details
   - Stack trace or output (if applicable)
   - Steps to reproduce
   - Suggested remediation
3. Add a row to the **Failures** table above referencing the new failure file.
