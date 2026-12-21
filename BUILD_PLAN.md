# PRODUCT BUILD PLAN
# AI CODEBASE CLEANER & INTELLIGENT ARCHITECTURE OPTIMIZER

**Product:** AI Codebase Cleaner & Intelligent Architecture Optimizer  
**Source:** Product Requirements Document (PRD) v2.0  
**Plan status:** Initial build plan  
**MVP scope:** Python only (FastAPI, Flask, Django)

---

# 1. EXECUTIVE SUMMARY

This plan defines how to build the AI Codebase Cleaner & Intelligent Architecture Optimizer as specified in the accompanying PRD.

The product is an AI-powered code intelligence and controlled refactoring platform. Its defining capability is understanding how an entire software project works before proposing modifications to its internal structure.

**Fundamental product principle (from PRD):**

> "Understand everything. Analyze every connection. Propose only necessary changes. Predict the impact. Validate in isolation. Obtain approval. Deliver safely. Preserve the ability to revert."

The build follows five sequential phases. No code modification capability is enabled until Phase 2 (sandbox) is complete. The original project source code is never modified during analysis or development.

---

# 2. PRODUCT VISION & SCOPE

## Vision

Build an AI-powered codebase intelligence platform that understands an entire software project, identifies architectural and code-quality problems, proposes safe improvements, validates changes, and delivers verified modifications without unnecessarily changing existing functionality.

## MVP Scope (In)

- Python project import (GitHub, Git URL, ZIP, local upload)
- Python AST + Tree-sitter parsing (≥99% parsing success on supported syntax)
- Framework detection: FastAPI, Flask, Django
- Immutable baseline snapshots
- Interactive codebase dependency graph (certain/inferred edges)
- Four-parameter intelligence rating system (Endpoint Health, Code Similarity, Execution Flexibility, Code Efficiency)
- Dead-code detection with confidence levels (high/medium/low)
- Dead Wait & Unnecessary Line Detector with classifications (provably dead/suspicious/protective)
- Dependency impact prediction and risk scoring (0–100)
- MicroVM/gVisor execution sandbox
- Baseline test execution in isolation
- Micro-fix mode (Mode A) — small, localized changes
- Structural refactor mode (Mode B) — requires developer approval
- Developer approval workflow
- Git branch / pull request delivery (original branch untouched)
- Change history and dependency-aware rollback
- User dashboard (Next.js, React, TypeScript, Tailwind)
- Optimization report generation
- AI safety & prompt-injection protections
- Data privacy controls (model provider selection, secret redaction, exclusions)

## MVP Scope (Out / Non-Goals)

From PRD Section 22:

1. No automatic business logic changes.
2. No automatic database schema alterations.
3. No runtime tuning without benchmarks.
4. No correctness guarantees without sufficient behavioral evidence.
5. No removal of synchronization merely because it appears inefficient.
6. No replacement of developer approval for architectural changes.
7. No execution of repository code outside isolated environments.
8. No automatic merges into protected branches.
9. No performance claims based only on static analysis.
10. No multi-language support in MVP (Python only).
11. No replacement of conventional testing, code review, or security auditing.

---

# 3. TEAM & ROLES

Recommended core team for MVP:

| Role | Responsibility |
|------|----------------|
| Product Owner | PRD ownership, prioritization, acceptance sign-off |
| Tech Lead / Backend Engineer | Python backend, FastAPI, analysis pipeline, sandbox |
| Frontend Engineer | Next.js, React, TypeScript, Tailwind, graph visualization |
| Code Intelligence Engineer | Tree-sitter, Python AST, dependency graph, transformation engine |
| DevOps / Infrastructure Engineer | MicroVM/gVisor, CI/CD, package mirrors, sandbox orchestration |
| QA / Test Engineer | Baseline tests, characterization tests, validation pipeline, flakiness gate |
| Security Engineer | Prompt-injection protection, secret detection, access controls, audit logs |

---

# 4. TECHNICAL ARCHITECTURE (FROM PRD SECTION 19)

## Frontend

- Next.js
- React
- TypeScript
- Tailwind CSS
- React Flow or Cytoscape.js (interactive dependency graph)

## Backend

- Python
- FastAPI
- PostgreSQL (metadata, change history, scores)
- Redis (caching, job queue)
- Background task processing (Celery or similar)

## Code Intelligence

- Tree-sitter
- Python AST
- Python static analysis tools
- Language Server Protocol (LSP)
- Dependency graph engine
- Deterministic transformation engine
- LLM-based architectural reasoning

## Execution Infrastructure

- MicroVM or gVisor isolation
- Disposable Git worktrees
- Controlled package mirrors
- Automated test runners
- Benchmarking tools

## Version Control

- Git snapshots
- Patch-based modifications
- Branch generation
- Pull request integration
- Dependency-aware rollback

---

# 5. PHASED IMPLEMENTATION PLAN

The build follows the five phases defined in PRD Section 20. Each phase has explicit deliverables, exit conditions, and acceptance criteria.

## Phase 1: Code Understanding

**Goal:** Accurately map supported Python projects without modifying their source.

### Deliverables

1. Project import module (GitHub, Git URL, ZIP, local upload)
2. File scanner and language detector
3. Framework detector (FastAPI, Flask, Django)
4. Dependency extractor (requirements.txt, setup.py, pyproject.toml, Pipfile)
5. Basic architecture graph builder (Project → Folder → File → Function/Class/Method)
6. Function and class discovery via Python AST + Tree-sitter
7. Test discovery (pytest, unittest)
8. Immutable baseline snapshot service (commit hash, file hashes, dependency info, analysis metadata)
9. Read-only analysis guarantee (original source never modified)

### Key Technical Tasks

- Set up Python backend (FastAPI) with project ingestion API
- Implement AST-based symbol extraction for Python
- Implement Tree-sitter parser for additional granularity
- Build graph data model with nodes: Project, Folder, File, Function, Class, Method, API endpoint, Database, External service, Dependency
- Build graph edges: Imports, Function calls, Inheritance, Data flow, API communication, Shared dependencies, Execution relationships
- Classify edges as Certain or Inferred with evidence and analysis method
- Implement baseline snapshot immutability (content-addressed hashing)

### Exit Condition

The system can accurately map supported Python projects without modifying their source.

### Acceptance Criteria

- Python file parsing success ≥99% on supported syntax
- Correctly classified dependency edges ≥95% in evaluation set
- Zero modifications to original project during analysis
- Baseline snapshot is immutable and recoverable

---

## Phase 2: Intelligence and Safe Execution

**Goal:** Identify and validate findings in isolation without changing the original project.

### Deliverables

1. Four-parameter scoring engine (Endpoint Health, Code Similarity, Execution Flexibility, Code Efficiency; 0–100 each)
2. Overall score formula with configurable weights (default 25/25/25/25)
3. Duplicate code detection
4. Dead-code detection with confidence levels (high/medium/low)
5. Dead Wait & Unnecessary Line Detector
6. Wait classification (provably dead / suspicious / protective)
7. Certain/inferred dependency edges
8. Risk scoring model (0–100) with thresholds:
   - 0–29 Low: sandbox validation + automatic delivery if gates pass
   - 30–59 Medium: developer approval required
   - 60–100 High: explicit approval + enhanced review
9. MicroVM or gVisor sandbox with isolation requirements
10. Baseline test execution in isolation
11. Static analysis integration
12. Validation pipeline (12 steps per PRD Section 10)

### Key Technical Tasks

- Implement scoring algorithms with missing-evidence handling (report as unavailable, not perfect score)
- Build duplicate detection (functions, algorithms, business logic, code blocks, API operations, DB queries)
- Build dead-code detector with static reachability analysis
- Build dead-wait detector (sleep, setTimeout, busy-wait, redundant await, sequential awaits, retry backoff, timeouts, locks/flushes)
- Implement wait flakiness gate (repeat tests up to 50 times, compare to baseline)
- Implement measurement requirements (before/after benchmark duration, runs, environment, variability, measured difference)
- Build risk scoring model with the 5-factor weighted formula
- Build sandbox: disposable worktree, no original file access, no production credentials, no unrestricted network, CPU/memory limits, timeouts, restricted filesystem, package allowlist, execution logs
- Build validation pipeline: baseline workspace → verify baseline → apply patch → syntax → static analysis → unit tests → integration tests → build → behavior comparison → repeated tests → benchmarks → validation report

### Exit Condition

The system can identify and validate findings in isolation without changing the original project.

### Acceptance Criteria

- Four scores computed for all important code components
- Dead-code confidence levels correctly assigned (high/medium/low)
- Wait classifications correctly assigned (provably dead/suspicious/protective)
- Sandbox isolation verified (no access to original files, no production creds, network disabled by default)
- Validation pipeline executes all 12 steps; failed mandatory check rejects change
- Original project remains untouched

---

## Phase 3: AI Refactoring

**Goal:** Proposed modifications are explainable, reviewable, and independently validated.

### Deliverables

1. Minimal patch generation engine
2. Mode A: Micro-fix (unused imports, self-assignments, redundant expressions, unreachable statements, redundant operations)
3. Mode B: Structural refactor (service extraction, function moves, class splits, dependency restructuring, new abstractions)
4. Structural refactor requires explicit developer approval
5. Dependency impact prediction (files, functions, classes, endpoints, dependencies, test coverage, DB, external integrations, public API, behavioral changes)
6. Impact report generator (change description, original vs proposed implementation, affected components, certain/inferred dependencies, breaking changes, risk score, required tests, approval requirements)
7. Before-and-after comparisons
8. Characterization test generation (with developer approval when no tests exist)
9. Developer approval workflow (inspect diff, impact report, test results, rollback info)
10. Behavior-preservation enforcement (outputs, interfaces, ordering, side effects, exceptions, transactions, DB consistency, auth, logging, API contracts, concurrency)

### Key Technical Tasks

- Build deterministic transformation engine for minimal line-level diffs
- Build Mode A micro-fix transformations with validation
- Build Mode B structural refactor with architecture diagram and dependency mapping
- Build impact prediction engine using graph edges (certain + inferred)
- Build risk classifier with thresholds and always-approve rules (public API, DB schema, security, auth, behavior changes, structural refactor)
- Build characterization test generator based on observable behavior
- Build approval UI/workflow in frontend
- Enforce behavior-preservation requirements across all transformations

### Exit Condition

Proposed modifications are explainable, reviewable, and independently validated.

### Acceptance Criteria

- Proposed micro-fixes passing mandatory validation ≥98%
- Structural refactors never auto-applied without developer approval
- All modifications include complete before-and-after diff
- Risk score computed for every proposed change
- Impact report includes all 9 required elements

---

## Phase 4: Controlled Delivery

**Goal:** Verified changes can be delivered without overwriting the user's working branch.

### Deliverables

1. Git branch generation (dedicated branch per modification set; original branch untouched)
2. Pull request creation integration
3. Change history store (file snapshots, line-level diffs, modification IDs, AI operation IDs, dependency relationships, test results, approval history, Git commit references)
4. Dependency-aware rollback (if B depends on A, revert B first or both together; safe reverse order; verify state; run regressions; report conflicts)
5. Final validation reports
6. Graph and score updates after delivery
7. Session-level rollback

### Key Technical Tasks

- Build Git integration: snapshots, patch-based modifications, branch generation, PR creation
- Build change history database schema
- Build dependency-aware rollback algorithm (topological reverse order)
- Build rollback verification (regression tests, conflict detection, no silent overwrite of later user changes)
- Build post-delivery graph and score refresh
- Build audit logging for all actions

### Exit Condition

Verified changes can be delivered without overwriting the user's working branch.

### Acceptance Criteria

- Accepted changes with complete audit history: 100%
- Successful rollback in controlled tests: 100%
- Unauthorized original-branch modifications: 0
- Regressions introduced by delivered changes: 0
- Unapproved high-risk modifications delivered: 0

---

## Phase 5: Product Expansion

**Goal:** Scale and extend beyond MVP.

### Deliverables

1. Advanced dashboards (project overview, code health, optimization opportunities, dead wait detector, dependency impact, sandbox, change history)
2. Incremental graph updates
3. Continuous project analysis (background jobs, caching)
4. Organization-level controls (access controls, audit history, project deletion)
5. Additional language support (beyond Python)
6. Advanced benchmarking (reproducible wall-clock measurements)
7. Self-hosted model support (private infrastructure, no external code transmission)
8. Data privacy controls (model provider selection, sensitive-file exclusions, secret redaction, minimum-context transmission, encryption, retention, deletion controls)

### Key Technical Tasks

- Implement incremental analysis with caching
- Build organization/team management and RBAC
- Add new language parsers (extensible per PRD Section 18)
- Build benchmarking framework with before/after measurement and variability reporting
- Build self-hosted LLM deployment option
- Build optimization report generator (all 16 required elements per PRD Section 17)

### Exit Condition

Product is ready for broader release with expanded language support, self-hosted option, and organization controls.

---

# 6. DETAILED TIMELINE (INDICATIVE)

| Phase | Duration | Focus |
|-------|----------|-------|
| Phase 1: Code Understanding | Weeks 1–6 | Import, scanning, graph, baseline |
| Phase 2: Intelligence & Safe Execution | Weeks 7–14 | Scoring, detection, sandbox, validation |
| Phase 3: AI Refactoring | Weeks 15–22 | Patch generation, modes, impact, approval |
| Phase 4: Controlled Delivery | Weeks 23–28 | Git delivery, rollback, history, reports |
| Phase 5: Product Expansion | Weeks 29+ | Dashboards, incremental, org controls, languages |

*Note: Timeline is indicative and should be adjusted based on team size and complexity.*

---

# 7. DELIVERABLES SUMMARY

| Phase | Key Deliverable | Exit Condition |
|-------|----------------|----------------|
| 1 | Import + graph + baseline snapshots | Maps Python projects without modifying source |
| 2 | Scoring + detection + sandbox + validation | Identifies and validates findings in isolation |
| 3 | Micro-fix + structural refactor + impact + approval | Modifications explainable, reviewable, validated |
| 4 | Git branch/PR + change history + rollback | Changes delivered without overwriting working branch |
| 5 | Dashboards + incremental + org controls + languages | Product ready for broader release |

---

# 8. SUCCESS METRICS & ACCEPTANCE TARGETS (FROM PRD SECTION 21)

| Metric | Target |
|--------|--------|
| Python file parsing success | ≥99% on supported syntax |
| Correctly classified dependency edges | ≥95% |
| Developer-confirmed high-confidence findings | ≥95% |
| Proposed micro-fixes passing mandatory validation | ≥98% |
| Accepted changes with complete audit history | 100% |
| Successful rollback in controlled tests | 100% |
| Unauthorized original-branch modifications | 0 |
| Regressions introduced by delivered changes | 0 |
| Unapproved high-risk modifications delivered | 0 |
| False automatic removals in safety evaluation | 0 |

**Hard release gate:** Any regression introduced by a delivered modification requires investigation, remediation, and revalidation before release.

**Lines removed are informational only** — never a standalone success metric.

---

# 9. RISK MANAGEMENT

| Risk | Mitigation |
|------|------------|
| Sandbox escape / code execution outside isolation | MicroVM/gVisor; network disabled by default; package allowlist; security review |
| False automatic removal of live code | Confidence levels (high/medium/low); developer approval for medium; report-only for low; no removal based solely on absent static reference |
| AI prompt injection | Treat repository files as untrusted; deterministic validation governs outcomes; model cannot self-approve; audit all actions |
| Regressions delivered to user | Mandatory validation pipeline; regression tests; hard release gate on any regression |
| Original branch overwritten | Git branch/PR delivery only; original branch untouched; zero unauthorized modifications target |
| Flakiness after wait removal | Flakiness gate (repeat up to 50×, compare baseline); unverified changes not auto-accepted |
| Performance claims without measurement | Reproducible benchmarks required; before/after duration; variability reported |

---

# 10. DEFINITION OF DONE (PER PHASE)

A phase is complete when:

1. All deliverables for the phase are implemented.
2. The phase exit condition is met.
3. Acceptance criteria for the phase pass against a developer-labeled benchmark corpus.
4. Security review confirms no original-project modification, no sandbox escape, and no prompt-injection bypass.
5. Product Owner signs off on the phase.

---

# 11. GOVERNANCE & APPROVAL

- **Product Owner** owns scope, prioritization, and phase sign-off.
- **Tech Lead** owns technical decisions and architecture conformance to the PRD.
- **Security Engineer** reviews sandbox, prompt-injection, and secret-handling controls before Phase 2 exit.
- **QA Lead** validates success metrics against the benchmark corpus before each phase exit.

No code modification capability (Phase 3+) is enabled until Phase 2 sandbox and validation are complete and signed off.

---

# 12. REFERENCE

- Source PRD: `PRD.md` (same folder)
- PRD Version: 2.0
- MVP Language: Python (FastAPI, Flask, Django)
