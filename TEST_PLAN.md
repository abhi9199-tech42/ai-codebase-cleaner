# TEST PLAN — AI CODEBASE CLEANER & INTELLIGENT ARCHITECTURE OPTIMIZER

**Product:** AI Codebase Cleaner & Intelligent Architecture Optimizer  
**Source:** PRD.md (v2.0), BUILD_PLAN.md  
**Plan status:** Initial test plan  
**MVP scope:** Python only (FastAPI, Flask, Django)

---

# 1. PURPOSE

This document defines how each build level (phase) will be tested, what evidence is required, and what pass/fail criteria determine whether a level is complete.

Every test result is recorded in `logs/BUILD_LOG.md`. Every failed test gets its own file under `logs/failures/<YYYYMMDD>-<slug>.md`.

---

# 2. TEST LEVELS (MAPPED TO BUILD PHASES)

| Level | Build Phase | Focus |
|-------|-------------|-------|
| L1 | Phase 1 — Code Understanding | Import, scanning, graph, baseline snapshots |
| L2 | Phase 2 — Intelligence & Safe Execution | Scoring, detection, sandbox, validation pipeline |
| L3 | Phase 3 — AI Refactoring | Micro-fix Mode A, structural refactor Mode B, impact, approval |
| L4 | Phase 4 — Controlled Delivery | Git branch/PR, change history, dependency-aware rollback |
| L5 | Phase 5 — Product Expansion | Dashboards, incremental analysis, org controls, extra languages |

---

# 3. GLOBAL PASS / FAIL RULES

## What makes a level PASS

A level is considered **PASS** when ALL of the following are true:

1. Every test case for that level has been executed.
2. Every test case has a recorded result (PASS / FAIL / BLOCKED).
3. All mandatory acceptance criteria from PRD Section 21 are met for that level.
4. No open failure file exists for that level without a documented remediation plan.
5. The original project source code has not been modified during testing (zero unauthorized modifications).
6. The Product Owner or Tech Lead signs off on the level exit condition.

## What makes a level FAIL

A level is considered **FAIL** when ANY of the following is true:

1. A mandatory acceptance criterion is not met.
2. A regression is introduced by a delivered modification (hard release gate per PRD).
3. An unapproved high-risk modification is delivered.
4. Original-branch modification is detected (unauthorized).
5. A false automatic removal occurs in safety evaluation.
6. Sandbox isolation is breached (access to original files, production credentials, or unrestricted network).

## Hard release gates (from PRD Section 21)

- Regressions introduced by delivered changes: **0** (any confirmed regression = block release)
- Unauthorized original-branch modifications: **0**
- Unapproved high-risk modifications delivered: **0**
- False automatic removals in safety evaluation: **0**

---

# 4. LEVEL L1 — PHASE 1: CODE UNDERSTANDING

## Objective

Verify the system can accurately map supported Python projects without modifying their source.

## What to test

| Test ID | Test case | Description |
|---------|-----------|-------------|
| L1-T1 | Project import | Import via GitHub URL, Git URL, ZIP upload, and local project upload. Each must succeed. |
| L1-T2 | Language detection | Detect Python in a mixed-language repo; correctly flag non-Python files as out-of-MVP scope. |
| L1-T3 | Framework detection | Identify FastAPI, Flask, and Django in sample projects. Correctly report "none" when no framework present. |
| L1-T4 | File scanning | Scan nested folder structure; detect all `.py` files; ignore `__pycache__`, `.pyc`, `.git`. |
| L1-T5 | Entry point detection | Identify `main.py`, `app.py`, `manage.py`, `wsgi.py`, `asgi.py`. |
| L1-T6 | API route detection | Detect FastAPI `@app.get`, Flask `@app.route`, Django `urls.py` patterns. |
| L1-T7 | Dependency extraction | Parse `requirements.txt`, `setup.py`, `pyproject.toml`, `Pipfile`. Resolve direct dependencies. |
| L1-T8 | Function/class discovery | Use Python AST + Tree-sitter to discover functions, classes, methods across files. |
| L1-T9 | Test discovery | Discover pytest and unittest test files (`test_*.py`, `*_test.py`, `tests/`). |
| L1-T10 | Baseline snapshot | Create immutable snapshot: commit hash, file hashes (SHA-256), dependency info, analysis metadata. Verify snapshot is read-only. |
| L1-T11 | Source immutability | Confirm zero bytes changed in original project during all L1 tests. |

## Pass criteria (from PRD Section 21)

- Python file parsing success: **≥99% on supported syntax**
- Correctly classified dependency edges: **≥95%** in evaluation set
- Unauthorized original-branch modifications: **0**

## Exit condition

> The system can accurately map supported Python projects without modifying their source.

---

# 5. LEVEL L2 — PHASE 2: INTELLIGENCE & SAFE EXECUTION

## Objective

Verify the system can identify and validate findings in isolation without changing the original project.

## What to test

| Test ID | Test case | Description |
|---------|-----------|-------------|
| L2-T1 | Four-parameter scoring | Compute Endpoint Health, Code Similarity, Execution Flexibility, Code Efficiency (0–100 each) for all components. Verify overall = weighted average (25/25/25/25 default). |
| L2-T2 | Missing evidence | When evidence is missing, score reports "unavailable" — never silently converts to 100. |
| L2-T3 | Configurable weights | User can change weights; overall score recalculates correctly. |
| L2-T4 | Duplicate detection | Detect duplicate functions, algorithms, code blocks, API operations, DB queries. Report similarity without claiming merge is required. |
| L2-T5 | Dead-code high confidence | Statically unreachable code, unreferenced locals (no side effects), unused imports (no init behavior). Eligible for sandbox removal. |
| L2-T6 | Dead-code medium confidence | Functions with no static callers, potentially unused classes. Flagged for approval, not auto-removed. |
| L2-T7 | Dead-code low confidence | Reflection, plugins, dynamic registration, externally invoked functions. Report only. |
| L2-T8 | Dead waits | Detect sleep without condition, setTimeout, busy-wait, redundant await, sequential awaits, retry backoff, excessive timeouts, redundant locks/flushes. |
| L2-T9 | Wait classification | Classify each wait as provably dead / suspicious / protective. Protective waits never auto-removed. |
| L2-T10 | Unnecessary lines | No-ops, self-assignments, empty blocks, commented-out code, debug prints, redundant re-validation, duplicate fetches. |
| L2-T11 | Sandbox isolation | MicroVM/gVisor: disposable worktree, no original file access, no production credentials, no unrestricted network, CPU/memory limits, timeouts, restricted filesystem, package allowlist, execution logs. |
| L2-T12 | Baseline test execution | Discover tests, run in isolation, record existing failures, identify missing coverage. |
| L2-T13 | Validation pipeline | All 12 steps: baseline workspace → verify baseline → apply patch → syntax → static analysis → unit tests → integration tests → build → behavior comparison → repeated tests → benchmarks → validation report. |
| L2-T14 | Failed check rejection | A failed mandatory check rejects the change. |
| L2-T15 | Flakiness gate | After wait removal: run tests, repeat up to 50×, compare to baseline, reject if new flakiness. |
| L2-T16 | Measurement requirements | Before/after benchmark duration, run count, environment, conditions, variability, measured difference. Never report theoretical savings as actual. |
| L2-T17 | Source immutability | Confirm zero bytes changed in original project during all L2 tests. |

## Pass criteria

- Developer-confirmed high-confidence findings: **≥95%**
- Proposed micro-fixes passing mandatory validation: **≥98%** (applies to L2/L3 boundary)
- False automatic removals in safety evaluation: **0**
- Unauthorized original-branch modifications: **0**

## Exit condition

> The system can identify and validate findings in isolation without changing the original project.

---

# 6. LEVEL L3 — PHASE 3: AI REFACTORING

## Objective

Verify proposed modifications are explainable, reviewable, and independently validated.

## What to test

| Test ID | Test case | Description |
|---------|-----------|-------------|
| L3-T1 | Minimal patch generation | Generate line-level minimal diffs for micro-fixes (unused imports, self-assignments, redundant expressions, unreachable statements). |
| L3-T2 | Mode A micro-fix | Apply micro-fix in sandbox. No unnecessary file restructuring. Interfaces and behavior preserved. Validation run. Exact modifications recorded. |
| L3-T3 | Mode B structural refactor | Service extraction, function moves, class splits, dependency restructuring, new abstractions. |
| L3-T4 | Structural refactor requires approval | Mode B is never auto-applied. Explicit developer approval required before application. |
| L3-T5 | Behavior preservation | Verify function outputs, public interfaces, execution order, side effects, exception behavior, transaction boundaries, DB consistency, auth, logging, API contracts, concurrency all preserved. |
| L3-T6 | Dependency impact prediction | For each change: files, functions, classes, endpoints, dependencies, test coverage, DB interactions, external integrations, public API changes, behavioral changes analyzed. |
| L3-T7 | Impact report | Includes change description, original vs proposed implementation, affected components, certain/inferred dependencies, breaking changes, risk score, required tests, approval requirements. |
| L3-T8 | Risk score | Compute 0–100 via formula: 0.25×Scope + 0.25×Dependency + 0.20×Behavioral + 0.15×TestGap + 0.15×Security. Classify: 0–29 Low, 30–59 Medium, 60–100 High. |
| L3-T9 | Risk thresholds & auto-approval | Low risk: auto-delivery only if all gates pass. Medium/High: developer approval required. Always-approve rules: public API, DB schema, security, auth, behavior change, structural refactor. |
| L3-T10 | Characterization tests | Generate characterization tests from observable behavior when no tests exist; require developer approval. |
| L3-T11 | Before-and-after comparison | Complete before-and-after diff for every modification. |
| L3-T12 | Source immutability | Confirm zero bytes changed in original project during all L3 tests. |

## Pass criteria

- Proposed micro-fixes passing mandatory validation: **≥98%**
- Unapproved high-risk modifications delivered: **0**
- Regressions introduced by delivered changes: **0**

## Exit condition

> Proposed modifications are explainable, reviewable, and independently validated.

---

# 7. LEVEL L4 — PHASE 4: CONTROLLED DELIVERY

## Objective

Verify verified changes can be delivered without overwriting the user's working branch.

## What to test

| Test ID | Test case | Description |
|---------|-----------|-------------|
| L4-T1 | Git branch generation | Dedicated branch per modification set. Original branch untouched. |
| L4-T2 | Pull request creation | PR created from dedicated branch. PR includes diff, impact report, test results, rollback info. |
| L4-T3 | Change history | Store file snapshots, line-level diffs, modification IDs, AI operation IDs, dependency relationships, test results, approval history, Git commit references. |
| L4-T4 | Dependency-aware rollback | If change B depends on A: revert B first or both together. Calculate safe reverse order. Revert dependents before prerequisites. |
| L4-T5 | Rollback verification | Verify resulting repository state after rollback. Run regression tests. Report conflicts. Never silently overwrite later user changes. |
| L4-T6 | Session-level rollback | Rollback all changes in a session atomically where required. |
| L4-T7 | Final validation report | Generated after delivery: tests passed/failed, benchmark results, scores before/after, approval history, branch/PR reference. |
| L4-T8 | Graph & score update | After delivery, update dependency graph, quality scores, and change history. |
| L4-T9 | Audit logging | All actions auditable. Model cannot self-approve its own modifications. |
| L4-T10 | Source immutability | Confirm zero bytes changed in original project during all L4 tests. |

## Pass criteria

- Accepted changes with complete audit history: **100%**
- Successful rollback in controlled tests: **100%**
- Unauthorized original-branch modifications: **0**
- Regressions introduced by delivered changes: **0**
- Unapproved high-risk modifications delivered: **0**

## Exit condition

> Verified changes can be delivered without overwriting the user's working branch.

---

# 8. LEVEL L5 — PHASE 5: PRODUCT EXPANSION

## Objective

Verify expanded capabilities work and do not regress MVP guarantees.

## What to test

| Test ID | Test case | Description |
|---------|-----------|-------------|
| L5-T1 | Advanced dashboards | Project overview, code health, optimization opportunities, dead wait detector, dependency impact, sandbox, change history all render and display correct data. |
| L5-T2 | Incremental graph updates | Graph updates efficiently after small changes without full re-analysis. Caching works. |
| L5-T3 | Continuous analysis | Background jobs run asynchronously. New commits trigger re-analysis of changed files only. |
| L5-T4 | Organization-level controls | Access controls, audit history, project deletion controls work. |
| L5-T5 | Additional language support | New language parser integrates independently (extensibility per PRD Section 18). MVP Python guarantees unchanged. |
| L5-T6 | Advanced benchmarking | Reproducible wall-clock measurements with before/after, run count, variability. |
| L5-T7 | Self-hosted model support | Self-hosted model deployment works; no code transmitted to external provider. |
| L5-T8 | Data privacy | Model provider selection, sensitive-file exclusions, secret redaction, minimum-context transmission, encryption, retention, deletion controls all function. |

## Pass criteria

- No regression in L1–L4 acceptance criteria.
- All L5 features functionally verified.

## Exit condition

> Product is ready for broader release with expanded language support, self-hosted option, and organization controls.

---

# 9. TEST ENVIRONMENT & SETUP

## Required environment

- Python 3.10+
- FastAPI backend service
- PostgreSQL + Redis (test instances)
- MicroVM or gVisor runtime (sandbox tests)
- Git (test repositories)
- Sample Python projects covering: FastAPI, Flask, Django, and plain Python
- Benchmarking tools (time, memory, CPU)

## Test data

Maintain a developer-labeled benchmark corpus of sample Python projects:

- Small (<50 files)
- Medium (50–500 files)
- Large (500+ files)
- With and without existing tests
- With known duplicates, dead code, dead waits
- With known unsafe patterns (reflection, dynamic imports, plugins)

---

# 10. FAILURE LOGGING

Every failed test must produce a failure file in `logs/failures/<YYYYMMDD>-<slug>.md` containing:

- **Test ID:** e.g., L2-T11
- **Test case:** short description
- **Timestamp (UTC):**
- **Level:** L1–L5
- **Expected result:**
- **Actual result:**
- **Error / failure details:**
- **Output / stack trace:**
- **Steps to reproduce:**
- **Suggested remediation:**
- **Status:** open / resolved / blocked

Add a row to the Failures table in `logs/BUILD_LOG.md` referencing the new file.

---

# 11. ACCEPTANCE METRICS SUMMARY (PRD SECTION 21)

| Metric | Target | Tested at |
|--------|--------|-----------|
| Python file parsing success | ≥99% on supported syntax | L1 |
| Correctly classified dependency edges | ≥95% | L1 |
| Developer-confirmed high-confidence findings | ≥95% | L2 |
| Proposed micro-fixes passing mandatory validation | ≥98% | L2/L3 |
| Accepted changes with complete audit history | 100% | L4 |
| Successful rollback in controlled tests | 100% | L4 |
| Unauthorized original-branch modifications | 0 | L1–L4 |
| Regressions introduced by delivered changes | 0 | L3/L4 (hard gate) |
| Unapproved high-risk modifications delivered | 0 | L3/L4 |
| False automatic removals in safety evaluation | 0 | L2 |

> Lines removed are informational metrics only — never a standalone success metric.

---

# 12. SIGN-OFF

| Role | Name | Level(s) signed | Date |
|------|------|-----------------|------|
| Product Owner | | | |
| Tech Lead | | | |
| QA Lead | | | |
| Security Engineer | | L2+ (sandbox, prompt injection, secrets) | |

A level is not complete until the required sign-offs are recorded above.
