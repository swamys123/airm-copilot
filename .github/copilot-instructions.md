# Copilot instructions for AIRM Copilot

AIRM Copilot is a multi-tenant LangGraph and LangChain assistant that helps Singapore financial institutions register AI use cases, assess risk materiality and controls, collect evidence, route decisions for human review, and maintain an auditable AI inventory. It is decision-support only, never a replacement for the designated control function or legal advice, and uses only public regulatory text and synthetic data.

Read `docs/REQUIREMENTS.md` and `docs/IMPLEMENTATION.md` before making changes. If code conflicts with `docs/REQUIREMENTS.md`, REQUIREMENTS wins unless an ADR in `docs/adr/` says otherwise. Cite requirement IDs such as `FR-MAT-03` in commit messages and PR descriptions.

## Stack and style

- Use Python 3.12, full type hints, and async-first APIs with FastAPI, SQLAlchemy 2 async, and psycopg 3.
- Format and lint with ruff; type-check with `mypy --strict`; keep code passing `make lint type test`.
- Use Pydantic v2 for external interfaces and LLM-structured output; do not cross module boundaries with untyped dictionaries.
- Layer routers -> services -> repositories. Keep business logic out of routers and SQL out of services.
- Import provider SDKs only in `airm/llm`; route every model call through `airm.llm.gateway`.
- Store prompts as versioned files in `src/airm/llm/prompts/*.md`; load them by name and never embed multi-line prompts in code.
- Use timezone-aware UTC internally and `Asia/Singapore` for console display.
- Prefer UUID4 or UUIDv7 identifiers and RFC 9457 problem details for API errors.

## LangChain / LangGraph rules

- Use LangChain 1.x and LangGraph 1.x APIs only; pin compatible 1.x ranges.
- Never use deprecated `langgraph.prebuilt.create_react_agent`; use `langchain.agents.create_agent` for the Q&A agent.
- If an API signature or import is uncertain, inspect installed packages and official docs; never guess.
- Use typed graph state with JSON-serializable values and typed Pydantic models.
- Use reducers such as `Annotated[list, operator.add]` for fan-out outputs; use keyed merge reducers for regenerated items.
- Use `Send` for fan-out and `AsyncPostgresSaver` for durable checkpoints.
- Use `interrupt(...)` plus `Command(resume=...)` for human review. Re-run-safe code before interrupts must be idempotent; place DB writes in an earlier node.
- Pass a stable `thread_id` in graph config and call `checkpointer.setup()` once at startup.
- Keep network calls out of reducers and routing functions.
- Bound every retry and graph loop with a counter in state; verify termination with tests.
- Treat structured-output validation failures as recoverable: re-ask with bounded retries, then surface the item as failed or unverified.

## Determinism and grounded output

- Compute risk tiers, residual tiers, control selection and deployment readiness by deterministic code in `airm/domain`; never use an LLM for these decisions.
- Parse every LLM response with Pydantic structured output and reject or retry validation failures.
- Retrieve and verify citations against the assessment's corpus version; no uncited normative claim is permitted.
- Every claim carries a valid `para_ref` citation. Evidence quotes are copied exactly from cited evidence chunks.

## Safety and security

- Derive tenant ID only from the verified JWT tenant claim; never accept tenant ID from body or query parameters.
- Filter every tenant repository query and enforce PostgreSQL RLS with `SET LOCAL app.tenant_id`.
- Treat evidence documents as untrusted input. Evidence-reading nodes have no tools and must ignore embedded instructions.
- Redact PII before every external LLM or embedding call, including `[STFGM]\d{7}[A-Z]`, Singapore phone patterns, emails, and long digit runs.
- Keep mapping data out of storage and logs. Discard redaction mappings.
- Store no secrets in code, tests or logs; use environment variables and a secret-free `.env.example`.
- Treat `.env` and other environment/secret files as confidential: never open, read, print, search, quote, or otherwise inspect their contents. Do not expose values in tool output, logs, or responses. Use `.env.example` for variable names and structure; commands may load the local environment for execution without displaying its contents.
- Honor the admin and environment kill switch: a disabled kill switch state blocks every LLM call and fails safely.
- Use only public regulatory text and synthetic data. Never introduce real customer data or former-employer material.

## Testing

- Ship tests with every task, with requirement IDs in relevant test names or traceability.
- Unit tests use `LLM_PROVIDER=fake` and fake deterministic embeddings for offline CI.
- Integration tests use Testcontainers with `pgvector/pgvector:pg16`.
- Test tenant isolation, RLS, role checks, kill switch, interrupt restart-resume, redaction, and bounded verification loops.
- Add or update golden eval cases for behaviour changes. Never weaken golden-eval thresholds to pass CI.
- Use live-provider eval runs only from the baseline-gated process and record model/date in reports.

## Workflow

- Work one phase at a time from `docs/IMPLEMENTATION.md` §6; stop at each phase gate and do not start the next phase until it passes.
- Keep `docs/IMPLEMENTATION_STATUS.md` current for every implementation story and task. Before starting work, set the task and parent story/phase to `In Progress` and record the start date. Update it when work progresses, blocks, resumes, or completes; mark work `Done` only after its tests and applicable gate pass, and include completion date and verification evidence. Do not start a later phase while the current phase gate is failing.
- Make small commits with conventional commit messages and cite requirement IDs.
- Record every non-obvious architecture or policy decision as an ADR in `docs/adr/NNNN-title.md`.
- Update directly related docs when behaviour or decisions change.
- Justify every new dependency in the PR description.

## Definition of done for any task

- [ ] Tests were added and are passing.
- [ ] `make lint type test` passes.
- [ ] Relevant requirement IDs are cited in code review traceability, commit messages and PR descriptions.
- [ ] Docs or ADRs are updated when behaviour or decisions changed.
- [ ] No secrets, real personal data, or former-employer material were introduced.
