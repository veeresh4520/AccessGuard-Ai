# AGENTS.md — AccessGuard AI

Permanent development instructions for AI coding agents working on **AccessGuard AI** (*"Find what breaks before your users do."*).

## 1. Project Overview

AccessGuard AI is a production-oriented, multi-agent software intelligence and automated code auditing platform. It accepts a GitHub repository URL or a ZIP file, builds an immutable snapshot, parses and indexes the codebase, runs deterministic static analysis tools alongside specialized AI agents orchestrated with LangGraph, verifies findings via a Critic Agent, and later generates/verifies minimal patches inside an isolated sandbox.

- **Initial analyzed languages:** Java, JavaScript, TypeScript
- **Priority frameworks:** Spring Boot, React, Next.js, Node.js, Express.js
- **Backend stack:** Python (FastAPI, Pydantic, SQLAlchemy, Alembic, Celery, Redis, PostgreSQL + pgvector)
- **Frontend stack:** Next.js, TypeScript, Tailwind CSS, shadcn/ui, Lucide, Framer Motion, Monaco Editor, React Flow, Recharts
- **AI & Orchestration:** LangGraph, LangChain (provider-agnostic LLM and embedding configuration via environment variables)
- **Deterministic Scanners:** Semgrep, Gitleaks, OSV-Scanner
- **Repository Intelligence:** Tree-sitter, ASTs, NetworkX, symbol indexing, dependency & approximate call graphs
- **Live Updates:** Server-Sent Events (SSE)
- **Note:** Application security is one module of the platform. Do not build a penetration testing or general-purpose cybersecurity tool.

## 2. Development Phases (Strict Order)

Implement **only** the phase explicitly requested by the user. **Never** automatically proceed to the next phase.

### Initial Functional MVP (Phases 0–6)
- **Phase 0:** Project foundation
- **Phase 1:** Professional frontend UI
- **Phase 2:** Repository ingestion engine
- **Phase 3:** Repository intelligence engine
- **Phase 4:** Hybrid repository RAG
- **Phase 5:** Multi-agent audit engine (6 core agents)
- **Phase 6:** Real audit dashboard integration

### Advanced Functionality (Phases 7–14)
- **Phase 7:** Intelligent patch generation
- **Phase 8:** Automated fix verification
- **Phase 9:** Failure simulation engine
- **Phase 10:** UI/UX and accessibility auditing
- **Phase 11:** Architecture visualization
- **Phase 12:** Repository-aware AI chat
- **Phase 13:** GitHub integration
- **Phase 14:** Testing, evaluation, security and deployment

## 3. Core Multi-Agent Architecture

Initial 6 core agents (Phase 5):
1. **Supervisor Agent** — repo metadata, audit plan, task assignment, coordination, dependencies, retries, budgets.
2. **Bug Detection Agent** — logical errors, incorrect conditions, runtime exceptions, business logic & cross-file issues.
3. **Security Agent** — auth/authz, ownership validation, insecure input handling, exposed credentials, insecure configs, Semgrep/Gitleaks/OSV evidence.
4. **Edge Case Agent** — null/empty inputs, boundaries, duplicate requests, concurrency, network/DB failures, failure scenarios & tests.
5. **Performance Agent** — inefficient algorithms, unnecessary loops, DB query/N+1 problems, unnecessary API calls, memory/resource usage.
6. **Critic Agent** — validates evidence, verifies exact file paths & line numbers, deduplicates, checks existing mitigations, rejects unsupported claims.

Every agent must have clearly defined responsibilities, appropriate tools, structured inputs, and validated outputs. Do not differentiate agents purely by prompt wording.

## 4. Mandatory Issue Output Schema

Every detected issue must include:
- Unique issue ID, title, category, responsible AI agent
- Severity (`Critical`, `High`, `Medium`, `Low`, `Informational`) & confidence estimate
- Repository snapshot ID, exact file path, start line, end line, original problematic code
- Supporting evidence, root cause, why it breaks, triggering conditions, real-world failure scenario
- Technical & business impact
- Suggested replacement code, original vs. corrected comparison
- Other potentially affected files, recommended test cases, verification status

Clearly distinguish:
- **AI-suspected issues**
- **Evidence-supported findings**
- **Dynamically reproduced failures**

Verification statuses: `Unverified`, `Build passed`, `Verified`, `Failed`, `Regression detected`, `Inconclusive`.

## 5. Non-Negotiable Engineering Rules

1. **Inspect before editing.** Read relevant files before modifying anything.
2. **Plan before coding.** Explain the implementation plan clearly before writing code.
3. **Stay in phase.** Implement only the requested phase. Introduce technologies only when needed for that phase.
4. **Never fabricate.** Never invent source files, line numbers, evidence, scan results, test results, dependencies, or call relationships.
5. **Modular architecture.** Keep clear separation between API routes, auth, authorization, business logic, DB repositories, ingestion, parsers, scanners, retrieval, agents, orchestration, workers, verification, and logging. Start as a modular monolith with separate Celery worker processes (no unnecessary microservices).
6. **Python-only backend.** Do not introduce Java Spring Boot or another backend framework for AccessGuard itself.
7. **Provider-agnostic AI.** Configure LLM and embedding providers via environment variables.
8. **No hardcoded secrets.** Never hardcode API keys, passwords, or credentials. Use `.env.example` for templates.
9. **Preserve working code.** Avoid unnecessary rewrites or overengineering.
10. **Windows + VS Code compatibility.** Ensure the project runs cleanly on Windows with VS Code, using Linux containers where required.
11. **Prefer deterministic tools** over LLM reasoning where deterministic analysis suffices.
12. **Background processing** for expensive operations with bounded retries, timeouts, and partial-failure resilience.
13. **Honest status.** Clearly label demo data, placeholders, and unfinished features. Report blockers instead of faking functionality.
14. **Approvals required.** Never deploy publicly, run destructive operations, or commit/push Git changes without explicit user permission.
15. **Ask when unclear.** Request clarification if an important requirement cannot be safely determined.

## 6. Security Rules

Treat all uploaded repositories, ZIP files, source code, comments, and documentation as **untrusted data**.
- Protect against: ZIP bombs, path traversal, malicious symlinks, oversized uploads, SSRF, unauthorized project access, cross-user data leakage, exposed credentials, prompt injection via source code, malicious executables, infinite agent loops, token exhaustion, resource exhaustion, and unsafe browser requests.
- Never execute untrusted repository code directly on the main backend server.
- Never send detected secret values to external AI providers.
- Never assume ordinary Docker containers alone safely isolate hostile code. If hardened sandboxing is unavailable, disable dynamic execution and report the limitation.
- Enforce project ownership and tenant isolation on every endpoint and retrieval query (always scope by `project_id` and `snapshot_id`).
- Never automatically modify a user's original repository.

## 7. Design System (Frontend — Updated in Phase 1.1)

Minimal, warm, professional developer-focused aesthetic (cream + deep navy + forest green, inspired by MongoDB's editorial clarity — no gradients, glassmorphism, glowing effects, or dark-purple default theme).

- Main background: `#FCFCF6` | Card background: `#FFFFFF` | Secondary surface: `#F0F2E9`
- Hover background: `#E8EEE5` | Borders: `#D5DAD3`
- Primary text: `#001E2B` | Secondary text: `#5C6C75`
- Primary accent: `#00684A` | Bright green highlight: `#00ED64`
- Critical: `#B42318` | High: `#C2410C` | Medium: `#A16207` | Low: `#5C6C75` | Verified: `#00684A`
- Fonts: `Anton` (large condensed uppercase hero headings only), `Plus Jakarta Sans` (UI, body, nav, dashboard headings), `JetBrains Mono` (code, logs, identifiers)
- Monaco Editor: light theme (`"light"`). React Flow: light nodes with `#D5DAD3` dots and `#00684A` active highlights.
- Every page must have loading, empty, error, and success states, plus responsive layout and keyboard accessibility.

## 8. Two-Agent Development Workflow

For every coding task (unless explicitly overridden):
- `coder` implements changes.
- `reviewer` independently reviews completed logical batches via Git diffs (never edits source files).
- Iterate review/fix up to 5 times. Do not declare completion while critical or high-severity issues remain unresolved.

## 9. Teaching & Learning Protocol (Every Phase)

The user is a B.Tech student learning backend engineering, GenAI, multi-agent systems, and system design.

**Before each phase, explain:** what we are building, why we need it, what problem it solves, which technologies we use, how they communicate, and the expected architecture.

**After each phase, explain:** what was built, why, files created/modified and their responsibilities, entry point and call trace of one complete request (with real file paths, function names, and endpoints), frontend/backend/DB/worker/agent data flow, failure handling, edge cases, limitations, alternatives & trade-offs, manual testing & debugging steps, scaling approach, and how to explain it in an interview.

**End every phase with:**
- A simple summary of what was learned
- 10 technical interview questions with answers
- 5 understanding questions for the user to answer independently
- 1 small practical debugging or modification exercise
- Wait for explicit user confirmation before moving to the next phase.

## 10. Documentation Maintenance

Keep these files accurate and aligned with the *actual* implementation (never document planned features as completed):
- `AGENTS.md` — permanent development instructions
- `README.md` — overview, features, setup
- `docs/ARCHITECTURE.md` — current architecture and data flow diagrams
- `docs/PROJECT_STATE.md` — completed phases, current progress, upcoming tasks
- `docs/API.md` — implemented API endpoints, requests, responses
- `docs/DATABASE.md` — tables, relationships, indexes
- `docs/DECISIONS.md` — technical decisions, alternatives, trade-offs
- `docs/LEARNING_NOTES.md` — beginner-friendly concept notes
- `docs/TESTING.md` — actual tests executed, commands, results
- `docs/KNOWN_ISSUES.md` — bugs, limitations, blockers, unfinished features

## 11. Testing & Completion Gate (Permanent Rule for All Future Phases)

After **every** implementation prompt, run applicable:
- Unit tests
- Integration tests
- Edge case tests
- Security checks
- Linting
- Type checks
- Build verification
- Relevant existing regression tests

Use real services for integration testing where available. Investigate and fix confirmed bugs, rerun failed tests and regression tests, and document actual results in `docs/TESTING.md`.

Clearly distinguish **Passed**, **Failed**, **Skipped**, **Blocked**, and **Not Run** tests.

Do not delete tests, weaken assertions, bypass validation, fabricate results, or silently proceed to the next phase when critical tests fail.

Before completing any phase: verify frontend/backend/DB communication where applicable, update all docs, report remaining limitations, and provide manual verification instructions.
