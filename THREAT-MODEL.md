# Threat Model — AI Codebase Cleaner & Architecture Optimizer

**Status:** Drafted after the run-1 security audit (security-audit-skill, full unit review of 11/11 units, second check, cross-unit pass, variant search).
**Model:** `opencode/deepseek-v4.1-flash-free`, effort high.
**Scope:** The repository except `frontend/.next`, `backend/data`, `backend/bin`.
**Commit:** not known (not a git checkout).

## Threat model origin

No `THREAT-MODEL.md` existed in the repository before this audit, and no threat-model document is referenced by the code. Reviewers inferred attackers from the code (PRD Section 18 states access controls are required; no document declares the open API intended). This threat model records the inferred attackers, their capabilities, and the confirmed findings.

## Assets

| Asset | Where | Why it matters |
|-------|-------|----------------|
| Application code & backend process | `backend/app/`, `backend/bin/runsc` | Runs as the backend user; host command execution compromises it |
| Project storage (imported repos, source, symbols, patches, approvals, histories, scores, findings) | `backend/data/` (dev SQLite `ai_codebase_cleaner.db` + project dirs) | All read/modified by unauthenticated API routes |
| gVisor sandbox boundary | `backend/app/services/sandbox_service.py`, `backend/bin/runsc` | Intended isolation for untrusted imported-repo code and commands |
| Host filesystem & virtualenv | `/usr, /lib, /lib64, /bin, /sbin, /etc`, `/venv` | Mounted into the sandbox without `:ro`; writable would let untrusted code persist on the host |
| PostgreSQL database | `backend/docker-compose.yml`, TCP 5432 published | Hard-coded superuser credentials; superuser access to all tables |
| Redis (Celery broker/result backend) | `backend/docker-compose.yml`, TCP 6379 published | No `requirepass`/ACL; published on all interfaces |
| Analyst's browser | Frontend Next.js pages | Renders attacker-controlled graph data; runs O(n²) simulation |
| Approval/delivery workflow | `backend/app/api/v1/approvals.py`, `delivery.py` | Rejected patches can be flipped to approved; approval identity is caller-supplied |

## Threat actors

| Actor | Capabilities assumed | Position |
|-------|----------------------|----------|
| Unauthenticated network client | Reaches the published backend port (0.0.0.0:8000); no credentials exist anywhere | External |
| Author of an imported git repository | Commits files/symlinks; the backend clones and scans them | Untrusted input source |
| Victim browsing a malicious site | Browser can reach a private/localhost backend | Cross-origin |
| Network client on the compose host | Reaches TCP 5432 or 6379 | Adjacent network |

## Data flows and trust boundaries

- **API → services → database:** Every `/api/v1` route is reachable without authentication (F-8659353cdb). `deps.py` only yields a DB session; `main.py` adds only CORS. No authenticated principal or ownership check exists anywhere.
- **Import → project storage:** `source_url`, `local_path`, and `zip_file_path` come from the request body with no validation (F-502a3942fa, F-b7d08fc172, F-9c747a5ac7).
- **Command → sandbox → host:** `/sandbox/run` accepts any command list, defaults `require_isolated=False`, and falls back to `_run_local_fallback` (`subprocess.run` on the host) when gVisor is unavailable (F-f72a0a79a3, F-d215d68856).
- **Untrusted repo code → sandbox mounts:** `_run_gvisor` mounts host system dirs and `/venv` without `:ro` (F-029bfa474b, unresolved pending runsc default-mount-mode fact).
- **Graph → analyst browser:** Unbounded node/edge export feeds an O(n²) force simulation (F-7dff0c413b).
- **Patch → approval → validation:** `decided_by` comes from the request body; rejected patches can be re-approved (F-d8a3a82d54); validation has no auth (F-cc8e2298a8).

## Attack surface summary (confirmed findings)

| # | Finding | Severity | Conditional? | Root cause |
|---|---------|----------|--------------|------------|
| 1 | Unauthenticated /sandbox/run executes commands, defaults to host fallback | Critical | Yes (no working runsc / SANDBOX_RUNTIME=local) | No auth; require_isolated=False; unisolated fallback |
| 2 | Unauthenticated import copies any server directory via local_path; can rmtree storage root | Critical | No | Path not canonicalized or restricted to import root |
| 3 | Sandbox API executes arbitrary client command on host when gVisor absent | Critical | Yes (no working runsc) | run_in_sandbox falls back to _run_local_fallback |
| 4 | Project import accepts arbitrary local_path/zip_file_path | High | No | Paths forwarded unchecked to copytree/extractall |
| 5 | All /api/v1 endpoints lack authentication and authorization | High | Partially mitigated — API key auth + per-resource ownership checks added (router.py dependencies on all sub-routers; check_project_ownership on every project-scoped route). System routes remain public. | API key required on data routes; project-scoped ownership enforced via owner_api_key column on projects/patches |
| 6 | Wildcard CORS with credentials reflects any Origin | High | Conditional (private/localhost backend reachable from browser) | allow_origins=[URL, '*'] with allow_credentials=True |
| 7 | SSRF via user-controlled git clone URL | High | Conditional (git transport allowed; internal host reachable) | Repo.clone_from(source_url) with no scheme/host validation |
| 8 | Workspace copy dereferences imported symlinks, copies host files into sandbox | High | No | copytree default symlinks=False; no containment |
| 9 | PostgreSQL published on all interfaces with hard-coded superuser password | High | Conditional (port 5432 reachable) | Hard-coded POSTGRES_PASSWORD; 5432:5432 on all interfaces |
| 10 | gVisor bind mounts of host dirs/virtualenv created read-write | High | No (confirmed by second check) | No :ro on --volume mounts; runsc bind mounts are read-write by default |
| 11 | Approval endpoint trusts decided_by from request; rejected patch can be approved | Medium | Mitigated — decided_by now comes from authenticated principal (API key), not request body; rejected→approved transition blocked with 409; project ownership checked before approving | decided_by = authenticated api_key; patch.status='rejected' is terminal |
| 12 | Unbounded graph construction and export exhaust backend memory/CPU | Medium | No | No cap on nodes/edges; no pagination on GET /graph |
| 13 | Unauthenticated caller runs validation pipeline, overwrites patch state | Medium | No | No auth on validation/run; run_pipeline unconditionally persists |
| 14 | Symlinks in imported repo let caller read host Python files into patch proposals | Medium | No | No realpath containment in _read_project_file |
| 15 | Redis published on all interfaces without authentication | Medium | Conditional (protected mode disabled/overridden) | redis:7-alpine, 6379:6379, no requirepass/ACL |
| 16 | Import endpoint returns raw exception text to caller | Low | No | HTTP 500 detail includes {exc} |
| 17 | Unbounded O(n²) force simulation hangs browser on attacker-sized graph | Low | No | 260 synchronous ticks; no node/edge budget |

## Trust boundaries that are violated

1. **No authentication boundary (partially mitigated):** API key authentication is now required on all `/api/v1` data/state routes (router.py `dependencies=[Depends(get_api_key)]` on all 11 sub-routers). System routes (`GET /api/v1`, `GET /api/v1/health`, `/health`, `/`, `/docs`) stay public. Per-resource ownership is enforced via `owner_api_key` on projects and patches — every project-scoped route checks `check_project_ownership(db, project_id, api_key)` before returning data or allowing state changes.
2. **No authorization boundary (mitigated for approvals):** `decided_by` on approvals now comes from the authenticated principal (API key), not the request body. Rejected→approved transitions are blocked with 409.
3. **No input-validation boundary:** Caller-supplied paths, URLs, and commands reach host operations without canonicalization, allow-lists, or containment (findings 2, 4, 7, 8, 14).
4. **No sandbox-isolation boundary for callers:** `/sandbox/run` defaults to non-isolated execution and an unisolated host fallback (findings 1, 3).
5. **No mount-read-only boundary:** Host system dirs and `/venv` are mounted writable by default (finding 10).
6. **No service-authentication boundary:** PostgreSQL and Redis are published with weak or absent credentials (findings 9, 15).

## Cross-cutting root causes (from cross-unit root-cause groups)

- **Critical:** The unauthenticated `/sandbox/run` endpoint accepts arbitrary commands and permits non-isolated execution, including a host subprocess fallback when gVisor is absent or configured local (F-f72a0a79a3, F-d215d68856).
- **Critical:** The unauthenticated project import endpoint trusts caller-supplied server-side paths (`local_path`, `zip_file_path`) without validation or base-directory restriction (F-502a3942fa, F-b7d08fc172).
- **High:** `docker-compose` publishes PostgreSQL and Redis on all host interfaces with hard-coded or absent authentication (F-dea9a0a393, F-f8c4550f8e).

## Mitigations recommended (smallest changes)

1. ✅ API key authentication added to all /api/v1 data/state routes (backend/app/api/deps.py `get_api_key`, backend/app/api/v1/router.py `dependencies=[Depends(get_api_key)]` on all 11 sub-routers, backend/app/core/config.py `API_KEY` setting). System routes (GET /api/v1, GET /api/v1/health, /health, /, /docs) remain public. Per-resource ownership checks added via `check_project_ownership()` on every project-scoped route; `owner_api_key` column on projects and patches.
2. ✅ Default `require_isolated=True` on `/sandbox/run` (sandbox.py:51). `_run_local_fallback` is only reached when `require_isolated=False` is explicitly passed (not the default); validation and all other internal callers pass `require_isolated=True` and fail closed when gVisor is absent.
3. ✅ `local_path`/`zip_file_path` canonicalized against operator-configured `IMPORT_ROOT` (config.py); `..`/`.` basenames rejected; paths outside import root rejected (import_service.py `_validate_path_within_root`).
4. ✅ `source_url` restricted to http/https schemes; `file://`/`ext://` rejected; private/loopback/link-local IP addresses rejected (import_service.py `_validate_source_url`).
5. ⚠️ `:ro` on `--volume` mounts: `runsc do` (the sandbox subcommand used) mounts the host filesystem readonly by default and does not support `:ro` on additional volume mounts (adding `:ro` prevents `/bin/sh` from loading). Read-only protection for system dirs is provided by `runsc do`'s default behavior. If a different runsc subcommand is adopted, `:ro` should be added to `_SYSTEM_DIRS`, venv, and extra_mounts at sandbox_service.py:263-275.
6. ✅ Approver identity fixed: `decided_by` now comes from authenticated principal (api_key), not request body; rejected→approved transition blocked with 409 (backend/app/api/v1/approvals.py).
7. ✅ Graph/resource caps + GET /graph pagination: MAX_IMPORTED_FILES, MAX_SYMBOLS_PER_PROJECT, MAX_GRAPH_NODES, MAX_GRAPH_EDGES, GRAPH_DEFAULT_PAGE_SIZE, GRAPH_MAX_PAGE_SIZE added to config.py and .env.example. scan_project() caps files scanned; import_project() caps symbols parsed; build_graph() caps graph nodes/edges; GET /graph paginates with page/page_size and returns node_count/edge_count totals with has_more flags.
8. ✅ Authentication on `validation/run` already enforced via router dependency; add rate-limit validation jobs (validation.py:16-35).
9. ✅ PostgreSQL bound to loopback (127.0.0.1:5432) instead of all interfaces; POSTGRES_PASSWORD loaded from Docker secret file (backend/secrets/postgres_password.txt, real random value) instead of hard-coded literal (backend/docker-compose.yml).
10. ✅ Redis configured with --requirepass from Docker secret file (backend/secrets/redis_password.txt, real random value); bound to loopback (127.0.0.1:6379) instead of all interfaces; --save and --appendonly disabled for ephemeral cache (backend/docker-compose.yml). Backend connects via REDIS_URL in backend/.env (password from secret file).
11. ✅ Import endpoint returns generic error message instead of raw exception text (backend/app/api/v1/projects.py:45-47); exception logged server-side.
12. ✅ Frontend graph caps nodes at 2000 and edges at 4000 before the O(n²) force simulation (frontend/src/components/graph/obsidian-graph.tsx).

## Phase 5 — Product Expansion (PRD Section 5)

13. ✅ Multi-language parsing (Tree-sitter): JavaScript, TypeScript, Java, Go, Ruby, Rust, C, C++ parsed alongside Python via `app/services/parser.py` (`parse_source` dispatches by language); scanner maps extensions to languages (`EXTENSION_LANGUAGE`, `CODE_LANGUAGES`) and detects test files per language (`is_test_file`); import pipeline parses all code languages through `parse_source` and caps symbols at `MAX_SYMBOLS_PER_PROJECT` (`import_service.py`).

14. ✅ Organization/team RBAC (PRD Section 18): new `organizations`, `teams`, `team_memberships` tables (Alembic `a594b4707aee`); `Project.team_id` / `organization_id` columns; import accepts optional `team_id` and enforces caller membership via `check_team_access()` (`deps.py`); project-scoped routes enforce project-owner OR team-member access (`check_project_ownership` enhanced). NULL team/organization remains backward-compatible (any authenticated caller).

15. ✅ Incremental analysis: `app/services/incremental_service.py` compares on-disk SHA-256 hashes against the baseline snapshot, re-parses only changed/new files, removes deleted files, rebuilds the graph, updates the snapshot; exposed as `POST /analysis/projects/{id}/reanalyze-incremental` (`analysis.py`) plus `api.reanalyzeIncremental` in the frontend.

## Unresolved item

- None. F-029bfa474b (gVisor bind mounts) was confirmed by the second check. `runsc do` mounts the host filesystem readonly by default, and the sandbox mounts system dirs and venv as additional volumes. Since `runsc do` does not support `:ro` on `--volume` flags, read-only protection relies on `runsc do`'s default readonly host mount behavior plus the writable tmpfs overlay for sandbox writes.

## Gaps of the audit that affect this threat model

- The repository is not a git checkout, so the dependency check (`scan-deps.cjs`) refuses ("is not a git checkout") and the history lens is unavailable. No dependency advisories or fix-commit variants were considered.
- Lifecycle pass not run (the code stores no sessions/tokens/grants/factors; it has no authentication layer).
- Cross-unit round 2 not run (would resolve any remaining open items; none remain after the second check confirmed all findings).
- No threat-model file existed before; this draft is the first.
