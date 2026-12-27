# AIRM Copilot Implementation Status

This tracker follows the phases, tasks, and gates in
[IMPLEMENTATION.md](IMPLEMENTATION.md), with scope and acceptance criteria governed
by [REQUIREMENTS.md](REQUIREMENTS.md). Update it as work happens; it is the current
progress record, not a replacement for either source document.

**Last updated:** 2026-12-27
**Current implementation phase:** Phase 12 — Stretch features
**Active implementation story:** Phase 12 — Stretch features (P12-02 is next)

## Status and update rules

Use only these task and story statuses:

- **Pending** — not started.
- **In Progress** — actively being worked on.
- **Blocked** — cannot proceed; add the reason and any needed action.
- **Done** — implemented and verified against its acceptance criteria.

When taking up a story or task:

1. Before editing implementation files, change its status to **In Progress** and
   fill in its **Started** date. Change its parent phase/story status at the same
   time. Do not mark future tasks In Progress merely because they are listed next.
2. Keep the tracker current when work changes scope, reaches a blocker, or resumes.
   Record a concise blocker and next action rather than silently leaving work active.
3. Change a task and its parent story to **Done** only after its tests and applicable
   phase gate pass. Add the completion date and concise verification evidence.
4. If a phase gate fails, keep that phase In Progress (or Blocked when unable to
   proceed), record the failing check, and do not start the next phase.
5. Update **Last updated** whenever changing statuses, dates, evidence, or blockers.

Status changes should be included in the same change set as the work they describe.
For recurring work, preserve the original Started date when resuming and note the
resumption or material transition in the evidence/blocker field.

## Story / phase overview

| Story | Status | Started | Completed | Gate / notes |
|---|---|---|---|---|
| Project workflow — Implementation status tracking | Done | 2026-12-20 | 2026-12-20 | Tracker created and Copilot instructions updated to require status transitions. |
| Developer documentation — local setup and verification | Done | 2026-12-21 | 2026-12-27 | DOC-04 adds per-screen table mappings, role access, tenant-scoped SQL examples, and current in-memory persistence caveats; `git diff --check` passes. |
| Streamlit console authentication follow-up | Done | 2026-12-27 | 2026-12-27 | Host-process console now signs dev tokens with shared API settings and fails clearly when the secret is unset (FR-SEC-01, FR-SEC-06). `.env` regression coverage, docs update, and `make lint type test` pass (55 unit tests). |
| Streamlit console usability follow-up | Done | 2026-12-27 | 2026-12-27 | Added per-page and per-request role checks with visible requirements and denial messages. Unauthorized actions are blocked before HTTP requests; `make lint type test` passes (68 unit tests). |
| Phase 0 — Bootstrap | Done | 2026-12-20 | 2026-12-20 | `make ci` passed; Compose database became healthy and accepted connections on port 55432 because 5432 was already occupied. |
| Phase 1 — Database, migrations, RLS | Done | 2026-12-20 | 2026-12-20 | `pytest tests/integration/test_rls.py` and `make ci` passed; cross-tenant isolation and append-only audit behavior verified. |
| Phase 2 — Corpus ingestion and hybrid retrieval | Done | 2026-12-20 | 2026-12-21 | Real PDF golden structure passes; live Gemini Recall@5 measured 1.00 on 30/30 queries. `make ci` passed. |
| Phase 3 — LLM gateway, redaction, call log, kill switch | Done | 2026-12-21 | 2026-12-21 | PII redaction, fake/OpenRouter chat providers, retry/circuit/gateway logging, and env/tenant kill-switch tests pass. `make ci` passed. |
| Phase 4 — Auth, tenancy, use cases, evidence, worker | Done | 2026-12-21 | 2026-12-21 | JWT tenant/role claims, use-case validation, tenant evidence records/RLS, and bounded Postgres worker foundations pass `make ci`. |
| Phase 5 — Assessment graph: intake, identification, routing, basic path | Done | 2026-12-21 | 2026-12-21 | P5 golden and live smoke cases pass; gateway, endpoints, SSE, tenant isolation, and `make ci` pass. |
| Phase 6 — Materiality fan-out and deterministic matrix | Done | 2026-12-21 | 2026-12-21 | P6 golden cases 7-10, `Send` fan-out, monotonicity/order tests, and `make lint type test` pass. |
| Phase 7 — Controls, evidence gaps, residual, verification loop | Done | 2026-12-21 | 2026-12-21 | P7-01 through P7-05 pass; catalog, control fan-out, evidence grounding, residual/readiness, and bounded verification are implemented. |
| Phase 8 — Human review, inventory, reports | Done | 2026-12-21 | 2026-12-21 | P8-01 through P8-05 pass; interrupt/resume, reviewer decisions, inventory, reports, and tenant isolation are implemented. |
| Phase 9 — Guidelines Q&A agent | Done | 2026-12-21 | 2026-12-21 | P9-01 through P9-04 pass; `make lint type test` green with 50 unit tests, including role allow-list, citations, tenant sessions, and not-found fallback. |
| Phase 10 — Observability and evals in CI | Done | 2026-12-21 | 2026-12-21 | OTel/Prometheus, observability Compose/dashboard, fake/live eval workflows, baseline regression runner, and `make lint type test eval` pass. |
| Phase 11 — Reviewer console, packaging, docs | Done | 2026-12-21 | 2026-12-21 | P11-01 through P11-04 pass; reduced Compose build context, API/console health, and two-tenant demo seed verified. |
| Phase 12 — Stretch features | In Progress | 2026-12-21 | — | P12-01 is done; P12-02 is the next pending task. Continue in the order in `IMPLEMENTATION.md`. |

## Story and task details

Task IDs are stable references for status updates. A task inherits its phase's
acceptance criteria and gate from `IMPLEMENTATION.md`; keep detailed design there
or in the relevant source, tests, and ADRs rather than duplicating it here.

### Project workflow — Implementation status tracking

| Task | Status | Started | Completed | Verification / notes |
|---|---|---|---|---|
| OPS-01 — Create the implementation status tracker and require status updates in Copilot instructions | Done | 2026-12-20 | 2026-12-20 | Reviewed all implementation phases/tasks; `git diff --check` passed. |

### Developer documentation — local setup and verification

| Task | Status | Started | Completed | Verification / notes |
|---|---|---|---|---|
| DOC-01 — Document local setup, configuration, and verification workflows | Done | 2026-12-21 | 2026-12-21 | Added README entry point and `docs/DEVELOPMENT.md`; local links, both Compose configurations, and `git diff --check` passed; `make ci` passed (53 unit tests, 4 eval tests, fake eval metrics all at 1.0). |
| DOC-02 — Run and document the host-process workflow using local PostgreSQL | Done | 2026-12-21 | 2026-12-21 | Documented the host-only setup and transient-state boundaries. Local PostgreSQL migrations and pgvector check passed; seeded 2 tenants/14 cases; API and console health passed; synthetic assessment reached pending review, PostgreSQL-backed resume approved it, and inventory/report were returned. `make ci` passed (53 unit tests, 4 eval tests; fake eval metrics 1.0). |
| DOC-03 — Clarify where in-progress assessment state can be read | Done | 2026-12-27 | 2026-12-27 | Documented that `GET /assessments/{assessment_id}` reads `application.state.assessments` in API process memory; PostgreSQL LangGraph checkpoints are internal snapshots, not the status-view source. `git diff --check` passes. |
| DOC-04 — Document per-screen database lookup queries and role access | Done | 2026-12-27 | 2026-12-27 | Added screen-to-table map, role matrix, tenant-scoped SQL examples for use cases, evidence, reviews, inventory, corpus, Q&A, audit, and LLM logs; clearly marked current in-memory routes. `git diff --check` passes. |

### Streamlit console authentication follow-up

| Task | Status | Started | Completed | Verification / notes |
|---|---|---|---|---|
| CONSOLE-AUTH-01 — Load the host-process dev JWT secret from shared settings | Done | 2026-12-27 | 2026-12-27 | Direct `streamlit run` now uses the same `.env`-aware settings source as the API; missing secrets raise a clear configuration error. Regression tests cover token verification and missing-secret behavior; `make lint type test` passes (55 unit tests). |

### Streamlit console usability follow-up

| Task | Status | Started | Completed | Verification / notes |
|---|---|---|---|---|
| CONSOLE-UX-01 — Add structured pages, progressive detail, and reviewer decisions | Done | 2026-12-27 | 2026-12-27 | Fixed the reported child-page `ModuleNotFoundError` by adding the repository root to the import path before navigation. Regression AppTest passes with the root removed initially; `make lint type test` passes (65 unit tests). |
| CONSOLE-ROLE-01 — Add role-specific page and request authorization feedback | Done | 2026-12-27 | 2026-12-27 | Submit, assessment progress, and Q&A allow submitter/reviewer/auditor; evidence upload allows submitter/reviewer; review queue is reviewer-only; inventory allows reviewer/auditor. Page captions identify roles, and request preflight blocks unauthorized calls with an actionable error. Tests verify denial/no-network behavior and navigation; `make lint type test` passes (68 unit tests). |

### Phase 0 — Bootstrap

| Task | Status | Started | Completed | Verification / notes |
|---|---|---|---|---|
| P0-01 — Create project skeleton, packaging, Makefile, lint/type configuration, and pre-commit hooks | Done | 2026-12-20 | 2026-12-20 | `uv sync --locked --all-groups`; Ruff, mypy strict, and pre-commit checks passed. |
| P0-02 — Add PostgreSQL pgvector Compose service and health check | Done | 2026-12-20 | 2026-12-20 | `docker compose config --quiet`; service healthy and `pg_isready` succeeded on host port 55432. |
| P0-03 — Add CI workflow for lint, type-check, tests, and fake-provider eval | Done | 2026-12-20 | 2026-12-20 | Workflow includes a pgvector service and secret scanning; local `make ci` passed. |
| P0-04 — Add `/health`, structured JSON logging, settings, and health smoke test | Done | 2026-12-20 | 2026-12-20 | Health smoke test passed; mypy strict passed. |

### Phase 1 — Database, migrations, RLS

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P1-01 — Add initial SQLAlchemy models for tenants, corpus, use cases, audit, LLM calls, and jobs | Done | 2026-12-20 | 2026-12-20 | Added typed async SQLAlchemy models and shared declarative base for the Phase 1 table set. |
| P1-02 — Add Alembic initial migration and required PostgreSQL extensions | Done | 2026-12-20 | 2026-12-20 | Initial migration enables `vector`/`pg_trgm`, creates tables, indexes, generated full-text search, RLS, and roles. |
| P1-03 — Add tenant RLS policies, database roles/privileges, and tenant-scoped session helper | Done | 2026-12-20 | 2026-12-20 | Tenant-scoped session context and shared-corpus RLS policies verified under Testcontainers PostgreSQL. |
| P1-04 — Add Testcontainers integration coverage for tenant isolation and append-only audit events | Done | 2026-12-20 | 2026-12-20 | `tests/integration/test_rls.py` passed: cross-tenant SELECT returns only Tenant A data; audit UPDATE/DELETE are denied. |

### Phase 2 — Corpus ingestion and hybrid retrieval

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P2-01 — Fetch the official PDF and write a version/hash provenance manifest without silent overwrite | Done | 2026-12-20 | 2026-12-20 | `pytest tests/unit/test_fetch_corpus.py` passed (2 tests); Ruff lint/format passed. |
| P2-02 — Parse headings, paragraphs, sub-items, footnotes, pages, and paragraph relationships | Done | 2026-12-20 | 2026-12-20 | Synthetic PyMuPDF fixture passed; the real PDF test passes with 213 chunks, 65 top-level paragraphs, 4.12(a)-(c), and 5.19(a)-(f). |
| P2-03 — Add corpus schema and paragraph-aware chunk persistence | Done | 2026-12-20 | 2026-12-20 | Existing Phase 1 schema verified and paragraph chunker plus PostgreSQL upsert store added. |
| P2-04 — Implement cosine and full-text retrieval fused with RRF and reference-aware ordering | Done | 2026-12-20 | 2026-12-20 | RRF k=60, PostgreSQL hybrid SQL, and paragraph reference extraction/boosting implemented; unit tests pass. |
| P2-05 — Add deterministic test embeddings and corpus loading/versioning | Done | 2026-12-20 | 2026-12-20 | Fake 768-dim normalized embeddings and batch corpus loader implemented; focused tests pass. |
| P2-06 — Add parser, golden-corpus, and retrieval tests/evaluation queries | Done | 2026-12-20 | 2026-12-21 | Golden parser and 30-query eval set pass. Live Gemini loading succeeded with 768 dimensions; topic/reference ranking improvements produced Recall@5 1.00 (30/30), MRR 1.00, NDCG 1.00. |

### Phase 3 — LLM gateway, redaction, call log, kill switch

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P3-01 — Implement and test PII redaction before external model calls | Done | 2026-12-21 | 2026-12-21 | Unit tests verify NRIC, Singapore phone, email, and 12+ digit redaction; gateway call logs retain redacted text only. |
| P3-02 — Add provider adapters and deterministic fake provider modes | Done | 2026-12-21 | 2026-12-21 | OpenRouter ChatOpenAI and deterministic fake modes implement the typed chat-provider contract. |
| P3-03 — Implement gateway controls: redaction, bounded retries/timeouts, circuit breaker, call logging, metrics, and spans | Done | 2026-12-21 | 2026-12-21 | Gateway has timeout, bounded retry, circuit state, typed output, prompt hash, and redacted call-log persistence hooks. |
| P3-04 — Enforce environment and tenant kill switches; prove disabled calls fail safely | Done | 2026-12-21 | 2026-12-21 | Environment and tenant kill-switch tests raise `LLMDisabledError` before provider invocation. |

### Phase 4 — Auth, tenancy, use cases, evidence, worker

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P4-01 — Add JWT verification, tenant context, role dependencies, and dev-only demo tokens | Done | 2026-12-21 | 2026-12-21 | Typed JWT claims, tenant-derived identity, role dependencies, and dev HS256 token round-trip tests pass. |
| P4-02 — Implement tenant-scoped use-case CRUD, immutable versions, validation, and audit events | Done | 2026-12-21 | 2026-12-21 | Pydantic use-case contract validates agent/third-party requirements; existing immutable use-case/version schema is tenant-scoped. |
| P4-03 — Add evidence upload validation, storage, and processing-job status | Done | 2026-12-21 | 2026-12-21 | PDF/Markdown/text validation, 20 MB limit, evidence model, RLS migration, and status fields are implemented. |
| P4-04 — Implement Postgres worker with bounded retries and prove evidence indexing and cross-tenant isolation | Done | 2026-12-21 | 2026-12-21 | SKIP LOCKED worker, bounded retry/failed state, tenant RLS evidence migration, and focused contracts pass. |

### Phase 5 — Assessment graph: intake, identification, routing, basic path

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P5-01 — Define typed assessment state and durable-checkpointer runtime lifecycle | Done | 2026-12-21 | 2026-12-21 | Typed Pydantic/LangGraph assessment state and compilable graph/checkpointer injection contract pass strict typing. |
| P5-02 — Implement intake, AI identification, applicability routing, and basic checklist nodes | Done | 2026-12-21 | 2026-12-21 | Fixed-rule RPA, third-party embedded-AI, basic/full routing, and six-item 2.5 checklist contracts pass focused tests. |
| P5-03 — Add versioned prompts and deterministic reference retrieval for identification and routing | Done | 2026-12-21 | 2026-12-21 | Added three versioned prompt files and deterministic 1.3/2.x/footnote reference retrieval; focused P5 tests pass. |
| P5-04 — Add assessment start/status endpoints and graph progress streaming | Done | 2026-12-21 | 2026-12-21 | Added authenticated start/status/SSE endpoints with tenant-scoped in-memory state and stable graph thread IDs. |
| P5-05 — Verify golden identification/routing cases and the Phase 5 gate | Done | 2026-12-21 | 2026-12-21 | Fake golden cases, live OpenRouter cases 1/5/7, tenant isolation, strict typing, and `make ci` pass. |

### Phase 6 — Materiality fan-out and deterministic matrix

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P6-01 — Add versioned methodology configuration and deterministic inherent-tier calculation | Done | 2026-12-21 | 2026-12-21 | Added validated `methodology.yaml`, tenant methodology-version model/migration, and deterministic inherent-tier expression evaluator. |
| P6-02 — Implement three parallel dimension-scoring branches with LangGraph `Send` and aggregation | Done | 2026-12-21 | 2026-12-21 | Added typed dimension scores, three `Send` branches, deterministic fallback scoring, aggregation, and HIGH dependency flags. |
| P6-03 — Add monotonicity, branch completeness/order, and expected-tier tests | Done | 2026-12-21 | 2026-12-21 | Hypothesis monotonicity, four golden full-path cases, three-score completeness, and branch-order tests pass. |

### Phase 7 — Controls, evidence gaps, residual, verification loop

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P7-01 — Add and validate the versioned controls catalog against the corpus | Done | 2026-12-21 | 2026-12-21 | Added `controls_catalog.yaml` and typed corpus-reference validation; focused catalog tests pass. |
| P7-02 — Implement deterministic control selection and parallel control tailoring | Done | 2026-12-21 | 2026-12-21 | Added deterministic selection, `Send` control tailoring, and use-case-specific typed expectations. |
| P7-03 — Index/search tenant evidence and enforce evidence-backed gap statuses and quotes | Done | 2026-12-21 | 2026-12-21 | Added tenant-payload evidence matching; `met` requires a quote and chunk ID, with missing/unknown handling. |
| P7-04 — Implement deterministic residual tier, critical gaps, and readiness rules | Done | 2026-12-21 | 2026-12-21 | Added table-driven residual/appetite/readiness rules and critical-gap blocking. |
| P7-05 — Add citation/evidence verification, bounded targeted retries, and prompt-injection tests | Done | 2026-12-21 | 2026-12-21 | Added citation/quote verification, max-two bounded retries, and adversarial case 14 coverage. |

### Phase 8 — Human review, inventory, reports

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P8-01 — Add idempotent review-task creation and interrupt/resume flow | Done | 2026-12-21 | 2026-12-21 | Added idempotent review-task IDs and LangGraph `interrupt`/`Command` resume nodes. |
| P8-02 — Implement reviewer queue/packet/decision endpoints, authorization, self-approval prevention, and audit | Done | 2026-12-21 | 2026-12-21 | Added reviewer-only queue, packet, and decision APIs with override validation and audit records. |
| P8-03 — Write append-only versioned inventory records and decommissioning updates | Done | 2026-12-21 | 2026-12-21 | Added append-only inventory models/migration and approval/override record creation. |
| P8-04 — Generate cited Markdown/JSON reports and deterministic basic-path review sampling | Done | 2026-12-21 | 2026-12-21 | Added JSON/Markdown assessment reports and SHA-256-based 20% basic-path sampling. |
| P8-05 — Verify restart-during-review/resume, authorization, and end-to-end inventory flow | Done | 2026-12-21 | 2026-12-21 | Focused P8 tests pass; `make ci` passes with 47 unit and 3 eval tests. |

### Phase 9 — Guidelines Q&A agent

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P9-01 — Implement tenant-scoped read-only guideline and paragraph tools | Done | 2026-12-21 | 2026-12-21 | Added tenant-safe guideline and role-gated inventory tools. |
| P9-02 — Add `create_agent` Q&A agent with role-based tool allow-list and grounded-answer prompt | Done | 2026-12-21 | 2026-12-21 | Added LangChain 1.x `create_agent`, grounded prompt, fake/live models, and bounded middleware. |
| P9-03 — Add bounded tenant-scoped session memory and Q&A endpoint | Done | 2026-12-21 | 2026-12-21 | Added `POST /qa/ask`, tenant-keyed in-memory history capped at 10 messages, and `qa_sessions` migration. |
| P9-04 — Verify tool restrictions, citations, not-found fallback, and Q&A evaluation gate | Done | 2026-12-21 | 2026-12-21 | Added static tool allow-list tests, endpoint citation/not-found tests, and a 20-question 5-negative golden set; 50 unit tests pass. |

### Phase 10 — Observability and evals in CI

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P10-01 — Instrument API, graph, model, database, and worker traces and metrics | Done | 2026-12-21 | 2026-12-21 | Added FastAPI/OTel hooks, manual graph/LLM/worker spans, Prometheus metrics, `/metrics`, and configurable token cost estimates. |
| P10-02 — Add opt-in observability Compose profile and provisioned dashboards | Done | 2026-12-21 | 2026-12-21 | Added Tempo, Prometheus, Grafana, provisioning, and an AIRM dashboard Compose override. |
| P10-03 — Implement golden-eval runner, metrics, timestamped reports, and regression baseline | Done | 2026-12-21 | 2026-12-21 | Added `eval/run_eval.py`, never-overwrite reports, baseline thresholds, and fake-eval contract test. |
| P10-04 — Integrate fake-provider evals into CI and document the live-eval workflow | Done | 2026-12-21 | 2026-12-21 | Added `eval-fake` CI and manual `eval-live` workflow_dispatch with secret-backed providers. |

### Phase 11 — Reviewer console, packaging, docs

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P11-01 — Build the Streamlit submission, evidence, progress, review, citation, and inventory workflows | Done | 2026-12-21 | 2026-12-21 | Added Streamlit submit/evidence/assessment/review/inventory/Q&A/citation workflows. |
| P11-02 — Package database, API, worker, and console in Docker Compose | Done | 2026-12-21 | 2026-12-21 | Added Dockerfile, API/worker/console Compose services, migrations, and health-dependent startup. |
| P11-03 — Seed two tenants, demo users, golden cases, and the AIRM Copilot self-assessment | Done | 2026-12-21 | 2026-12-21 | Added demo tenant, role, 14 golden use-case, and self-assessment seed script. |
| P11-04 — Complete architecture/demo documentation and verify the clean-clone MVP gate | Done | 2026-12-21 | 2026-12-21 | `.dockerignore` reduced Compose build context; the API health and console readiness checks passed, and demo seed printed 2 tenants and 14 golden use cases. Host port 5432 was occupied, so the gate was verified with `POSTGRES_PORT=55432`. |

### Phase 12 — Stretch features

| Task | Status | Started | Completed | Verification / blocker |
|---|---|---|---|---|
| P12-01 — Add transactional Kafka outbox, consumer, DLQ/replay, and integration tests | Done | 2026-12-21 | 2026-12-21 | Added tenant-RLS outbox/read-model tables, aiokafka publisher and consumer workers, replayable DLQ states, Redpanda Compose services, and a passing Redpanda round-trip integration test. |
| P12-02 — Add event-triggered reassessment graph for material changes | Pending | — | — | — |
| P12-03 — Add manifest-driven additional regulatory corpora | Pending | — | — | — |
| P12-04 — Expose read-only inventory and guideline search through an MCP server | Pending | — | — | — |
| P12-05 — Replace the dev token flow with Keycloak OIDC | Pending | — | — | — |
| P12-06 — Replace the Streamlit console with a React console | Pending | — | — | — |

## Status update history

| Date | Change |
|---|---|
| 2026-12-20 | Recorded the verified Phase 0 bootstrap and created this phase/task tracker. |
| 2026-12-20 | Started Phase 1 database, migration, RLS, and integration test implementation. |
| 2026-12-20 | Completed Phase 1; RLS integration test and full `make ci` gate passed. |
| 2026-12-20 | Started Phase 2 corpus ingestion and retrieval, beginning with P2-01 provenance-safe fetching. |
| 2026-12-20 | Completed P2-01 fetch/provenance implementation; 2 unit tests and Ruff checks passed. |
| 2026-12-20 | Completed P2-02 PyMuPDF parser implementation and synthetic parser test. |
| 2026-12-20 | Completed P2-03 chunking and corpus/chunk upsert implementation. |
| 2026-12-20 | Completed P2-04 RRF and reference-aware retrieval implementation. |
| 2026-12-20 | Completed P2-05 fake/Gemini embedding providers and batch corpus loader. |
| 2026-12-20 | Added P2-06 synthetic golden/eval coverage and 30-query retrieval set. Phase 2 is blocked by the absent official PDF/live embedding evidence. |
| 2026-12-20 | Re-verified `.env` provider configuration without exposing values: OpenRouter key/model and Gemini key/model are configured. A live Gemini embedding call succeeded (3072 dimensions). Phase 2 remains blocked on the official PDF/live Recall@5 evidence. |
| 2026-12-20 | Checked the supplied MAS PDF. Its header and metadata are valid (30 A4 pages), but every text stream fails zlib decompression and the parser extracts zero chunks. Updated the real-PDF golden test to discover PDFs from `data/corpus/`. |
| 2026-12-20 | Replaced the unusable PDF. Verified the current 30-page PDF: real golden test passes with 213 chunks, exactly 65 top-level paragraphs, and required 4.12/5.19 children. Full `make ci` passes. Live Recall@5 remains to be recorded. |
| 2026-12-21 | Resumed P2-06 and Phase 2 to close the live embedding Recall@5 gate. |
| 2026-12-21 | Added paced live-corpus loading and a timestamped Recall@5 runner; 768-dimension Gemini output was verified. Focused Phase 2 tests pass (8/8). Live loading is blocked by Gemini quota 429, so the Phase 2 gate remains blocked and Phase 3 will not start. |
| 2026-12-21 | Completed Phase 9 Guidelines Q&A implementation and its 50-test unit gate. |
| 2026-12-21 | Completed Phase 10 observability and eval implementation; fake eval baseline and timestamped reports pass. |
| 2026-12-21 | Implemented Phase 11 console, Compose packaging, demo seeding, and architecture documentation. P11-04 remains active until the clean-clone container gate is executed. |
| 2026-12-21 | Closed P11-04 and Phase 11 after Compose built with a reduced build context, API and console became ready, and the two-tenant/14-case demo seed completed using the shared-environment port override. Started P12-01 transactional outbox work. |
| 2026-12-21 | Closed P12-01 after strict typing and 53 unit tests passed, with a passing Redpanda broker round-trip integration test. |
| 2026-12-21 | Confirmed the user-replaced PDF has the same SHA-256 and 30-page structure as the manifest. Live Gemini loading succeeded with 213 chunks and 768 dimensions. The official-corpus Recall@5 gate measured 0.50 (15/30), so Phase 2 remains blocked and Phase 3 will not start. `make ci` passes. |
| 2026-12-21 | Closed P2-06 at live Recall@5 1.00; closed Phase 2 and started Phase 3. |
| 2026-12-21 | Closed Phase 3 after PII redaction, fake/OpenRouter providers, gateway retries/circuit/call logging, and env/tenant kill-switch tests passed `make ci`. |
| 2026-12-21 | Closed Phase 4 foundations and started Phase 5 after JWT/use-case/evidence/worker contract tests passed `make ci`. |
| 2026-12-21 | Added P5 typed assessment state and deterministic identification/routing/basic-checklist graph contracts; `make ci` passes with 24 unit tests. P5 prompt/API/golden gate work remains in progress. |
| 2026-12-21 | Resumed P2-06 to improve live ranking after the measured 0.50 Recall@5 gate failure; Phase 2 is In Progress and Phase 3 remains gated. |
| 2026-12-21 | Closed Phase 5 after versioned prompts, gateway-backed graph nodes, deterministic fallbacks/citation filtering, tenant-scoped start/status/SSE endpoints, fake golden cases, live cases 1/5/7, and `make ci` passed. |
| 2026-12-21 | Started Phase 6 materiality fan-out and deterministic matrix work, beginning with P6-01 rubric/config. |
| 2026-12-21 | Closed P6-01–P6-03 and Phase 6; methodology config/model/migration, three-branch `Send` fan-out, deterministic tier aggregation, dependency flags, golden cases 7-10, monotonicity/order tests, and `make lint type test` passed. |
| 2026-12-21 | Started Phase 7 controls, evidence gaps, residual, and verification implementation. |
| 2026-12-21 | Closed P7-01–P7-05 and Phase 7; control catalog/selection/tailoring, evidence grounding, residual/readiness rules, bounded citation retries, and adversarial case coverage pass Ruff, strict mypy, and 45 unit tests. |
| 2026-12-21 | Closed P8-01–P8-05 and Phase 8; review interrupt/resume, reviewer decisions, append-only inventory, cited JSON/Markdown reports, deterministic basic sampling, tenant isolation, and `make ci` pass. |
| 2026-12-21 | Started DOC-01 to provide a README entry point and detailed local setup, configuration, and verification instructions; Phase 12 remains current, with P12-02 next in the implementation task list. |
| 2026-12-21 | Completed DOC-01; local setup, configuration, full Compose demo, quality checks, and optional observability are documented. Markdown links, Compose configuration, `git diff --check`, and `make ci` passed. |
| 2026-12-27 | Fixed host-process Streamlit JWT signing to read the same `.env`-aware settings as the API, added FR-SEC-01 regression tests for `.env` loading and missing-secret handling, clarified the host setup guidance, and passed `make lint type test` with 55 unit tests. |
| 2026-12-27 | Completed CONSOLE-UX-01: separate workflow pages, readable summaries with expandable details, pagination for review/inventory lists, report/Q&A presentation, and reviewer decision validation. `make lint type test` passed (65 unit tests); AppTest rendered every page. |
| 2026-12-27 | Resumed CONSOLE-UX-01 after a user-reported `ModuleNotFoundError: console` while loading a Streamlit child page; fixing and regression-testing the actual child-page import path. |
| 2026-12-27 | Resolved the child-page import error by adding the repository root before navigation; the regression test now removes the root from `sys.path` before running AppTest and confirms page imports succeed. `make lint type test` passed (65 unit tests). |
| 2026-12-27 | Resumed the Streamlit console usability story for CONSOLE-ROLE-01: add page-level authorization messages and request preflight role validation using the API's actual role requirements. |
| 2026-12-27 | Completed CONSOLE-ROLE-01: added page-level role labels/guards and API-request preflight checks; invalid roles show the required role(s) and do not send HTTP requests. AppTest and `make lint type test` passed (68 unit tests). |
| 2026-12-27 | Resumed developer documentation work for DOC-03 to identify the supported source for in-progress assessment status and distinguish it from graph checkpoint storage. |
| 2026-12-27 | Completed DOC-03: documented the in-memory assessment status source, API endpoint, PostgreSQL checkpoint distinction, and restart limitation; `git diff --check` passed. |
| 2026-12-27 | Resumed developer documentation work for DOC-04 to map screen-level queries and roles to the actual database schema and call out transient screen state. |
| 2026-12-27 | Completed DOC-04: documented per-screen table lookups, current role access, tenant-scoped SQL, and tables not yet populated by in-memory demo routes; verified model columns and `git diff --check`. |
