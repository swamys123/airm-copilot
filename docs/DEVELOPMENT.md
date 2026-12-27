# Local development and verification

This guide covers a host-process workflow using either a local PostgreSQL
server or a Compose-managed database, the full Compose demo, and the project's
quality checks. Docker is optional when using host PostgreSQL. Use synthetic
data only. The application is decision support; it does not replace the
designated control function or provide legal advice.

## Prerequisites

- Git
- Python (the project requires Python 3.12)
- Internet access for initial dependency downloads; corpus fetching and
  container-image downloads are only needed when those workflows are selected

For the no-container workflow, install PostgreSQL 16 with the `pgvector`
extension on the host. Docker Engine and the Compose plugin are needed only for
the Compose workflows below.

Install `uv` with Python's package installer, then confirm it is on your PATH:

```sh
python3 -m pip install --user uv
uv --version
```

If `uv` is not found after installation, add Python's user-level scripts
directory to your PATH or reopen the terminal. Confirm Python 3.12 is available:

```sh
uv python install 3.12
uv python find 3.12
```

For the no-container workflow, also check PostgreSQL:

```sh
pg_isready --host 127.0.0.1 --port 5432
```

For Compose workflows, also check:

```sh
docker compose version
docker info
```

## Install and configure

1. From the repository root, install the locked project and development
   dependencies:

   ```sh
   uv sync --locked --all-groups
   ```

   `uv sync` uses the existing `.venv` virtual environment, or creates it if
   it is not present. You do not need to activate the environment when running
   commands with `uv run`.

2. If you do not already have a local environment file, create one from the
   checked-in, secret-free template. Do not overwrite an existing `.env`:

   ```sh
   test -f .env || cp .env.example .env
   ```

   Do not commit `.env` or paste secret values into source files, logs, or
   support messages.

3. Keep the offline-safe defaults for routine development:

   ```dotenv
   LLM_PROVIDER=fake
   EMBEDDING_PROVIDER=fake
   AI_KILL_SWITCH=false
   ```

   The fake providers avoid external model calls. Setting `AI_KILL_SWITCH=true`
   intentionally blocks model calls.

4. For the API and console, set `JWT_SECRET` in `.env` to a locally generated
   secret of at least 32 characters. Use the same value for both processes.
   Compose supplies a development-only fallback when the value is blank; do
   not reuse that fallback outside this local demo.

### Optional external providers

Live provider calls are not required for local verification. If you explicitly
need them, configure the provider selection and its credentials in your
untracked `.env` file:

| Purpose | Settings |
|---|---|
| OpenRouter chat | `LLM_PROVIDER=openrouter`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` |
| Gemini embeddings | `EMBEDDING_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_EMBEDDING_MODEL` |

Supply credentials through your local environment only. Do not put them in
documentation, commits, or test fixtures. Keep the kill switch off only when
you intend to permit provider calls. Optional tracing settings are
`OTEL_EXPORTER_OTLP_ENDPOINT`, `LANGSMITH_TRACING`, and `LANGSMITH_API_KEY`;
these are not needed for the default local setup.

## Option A: API and PostgreSQL on the host (no Docker)

This runs PostgreSQL, the API, and the console as host processes. It does not
start or depend on Docker containers.

1. Make sure PostgreSQL is running and that the `DATABASE_URL` and
   `CHECKPOINT_DB_URL` values in `.env` point to the same local database. The
   database user must be allowed to run migrations and create the PostgreSQL
   extensions used by the schema (`vector` and `pg_trgm`).

   ```sh
   pg_isready --host 127.0.0.1 --port 5432
   ```

2. Install the schema and seed the synthetic demo tenants/use cases:

   ```sh
   uv run --locked alembic upgrade head
   uv run --locked python scripts/seed_demo.py
   ```

3. Before loading the public MAS corpus, connect to the same database used by
   `DATABASE_URL` and check its corpus metadata and paragraph chunks. The
   metadata is stored in `corpora`; the loaded paragraphs are stored in
   `guideline_chunks`:

   ```sh
   psql -h 127.0.0.1 -p 5432 -U airm -d airm
   ```

   ```sql
   SELECT c.id, c.document_name, c.version, c.is_active,
          count(gc.id) AS chunk_count
   FROM corpora AS c
   LEFT JOIN guideline_chunks AS gc ON gc.corpus_id = c.id
   WHERE c.document_name = 'MAS Guidelines on Artificial Intelligence Risk Management'
   GROUP BY c.id, c.document_name, c.version, c.is_active, c.retrieved_at
   ORDER BY c.is_active DESC, c.retrieved_at DESC;
   ```

   If an active row has `chunk_count` greater than zero, the corpus is already
   loaded; skip the fetch and load commands. Otherwise, fetch the PDF and
   manifest if they are not already present locally, then load the corpus. The
   fake embedding provider keeps loading offline-safe:

   ```sh
   uv run --locked python scripts/fetch_corpus.py
   EMBEDDING_PROVIDER=fake uv run --locked python scripts/load_corpus.py --batch-size 256
   ```

   Adjust the `psql` connection options to match your local PostgreSQL setup.

4. Start the API in a terminal. The command keeps model and embedding calls
   local even if `.env` selects an external provider:

   ```sh
   LLM_PROVIDER=fake EMBEDDING_PROVIDER=fake \
     uv run --locked uvicorn airm.api.main:app --host 127.0.0.1 --port 8000
   ```

   On startup, the API initializes its LangGraph checkpoint tables in the
   PostgreSQL database configured by `CHECKPOINT_DB_URL`.

5. In a second terminal, start the Streamlit console. `--env-file` passes the
   same local JWT setting to the console process:

   ```sh
   uv run --locked --env-file .env streamlit run console/streamlit_app.py \
     --server.address=127.0.0.1 --server.port=8501 --server.headless=true
   ```

   Open <http://127.0.0.1:8501>. If Streamlit asks for an email on first start,
   press Enter to continue; this is Streamlit's startup prompt, not an
   application login.

6. Verify both processes:

   ```sh
   curl --fail http://127.0.0.1:8000/health
   curl --fail http://127.0.0.1:8501/_stcore/health
   ```

   The API health endpoint returns `{"status":"ok"}`; the console health
   endpoint returns `ok`.

7. Walk through an assessment with synthetic input: submit a use case, watch
   its status until it is pending review, inspect the review packet, approve or
   override it as a different reviewer, then inspect the inventory and
   assessment report. The API routes are documented at
   <http://127.0.0.1:8000/docs>. Overrides require a reason and a new tier.
   The reviewer console currently displays the queue; use the reviewer decision
   API for the approve/override action.

   The assessment graph checkpoints in PostgreSQL, but API-managed review,
   inventory, evidence-upload, and some assessment display state is held in
   process memory. Restarting the API loses that transient state, so this is a
   local demonstration workflow, not a durable deployment. The standalone
   `scripts/worker_loop.py` is currently a placeholder; evidence processing
   and Kafka outbox workers are not part of this host-only smoke run.
   The fake-provider Q&A path also uses in-memory corpus chunks that the default
   API startup does not currently hydrate from PostgreSQL; validate Q&A through
   its eval suite rather than treating it as part of this host-process smoke run.

## Option B: API on the host, PostgreSQL in Compose

This workflow is useful for developing Python code while keeping PostgreSQL 16
with pgvector in a container.

1. Start only the database:

   ```sh
   make up
   docker compose ps
   ```

   Wait until the `db` service is healthy.

2. Apply database migrations from the repository root:

   ```sh
   uv run --locked alembic upgrade head
   ```

3. Start the API in a separate terminal:

   ```sh
   uv run --locked uvicorn airm.api.main:app --host 127.0.0.1 --port 8000
   ```

4. In another terminal, check the API health endpoint:

   ```sh
   curl --fail http://127.0.0.1:8000/health
   ```

   Expected response:

   ```json
   {"status":"ok"}
   ```

The `.env.example` database URLs use `localhost:5432`, matching the default
Compose host port. If you use another port, update `POSTGRES_PORT`,
`DATABASE_URL`, and `CHECKPOINT_DB_URL` in `.env` to use that host port before
running migrations, the API, or host-side scripts.

## Option C: full Compose demo

This starts the database, API, worker, Redpanda services, and Streamlit console.
The API container applies Alembic migrations during startup.

1. From the repository root, build and start the services:

   ```sh
   docker compose up --build -d
   docker compose ps
   ```

2. Seed synthetic demo data from the host:

   ```sh
   uv run --locked python scripts/seed_demo.py
   ```

   The seed script connects using `DATABASE_URL` from `.env`; make sure that
   host URL points to the Compose database port. It creates two demo tenants
   with 14 synthetic golden use-case examples each.

3. Check API readiness and open the console:

   ```sh
   curl --fail http://127.0.0.1:8000/health
   ```

   Open <http://127.0.0.1:8501> in a browser. Use only synthetic inputs. The
   development console uses demo authentication and is not suitable for
   production.

Useful container commands:

```sh
docker compose logs --tail=100 api
docker compose logs --tail=100 console
docker compose ps
```

Some demo workflows keep transient state in the API process. Treat the Compose
stack as a local smoke-test/demo environment, not as a durable or production
deployment.

## Test the application through the UI

These steps use the Streamlit console and synthetic data only. Start the
host-process setup in Option A or the full Compose demo in Option C, then open
<http://127.0.0.1:8501>. The console connects to the API automatically.
Compose uses fake LLM and embedding providers by default.

### 1. Select the submitter role

There is no separate login button. The console creates a development token
automatically from the controls in the **Demo login** sidebar. If the sidebar
is collapsed, expand it with the arrow at the upper-left of the page.

1. Keep the **Tenant UUID** at its default value for this local demo. Use the
   same tenant UUID when switching between submitter and reviewer roles.
2. Set **Subject** to `submitter@demo.local`.
3. Choose **submitter** from **Role**. The token is refreshed automatically;
   no login action is needed.

For host-process mode, the API and console use the same `JWT_SECRET` from
`.env`. Start both processes from the repository root so the settings loader
can find that file. The documented `uv run --env-file .env` command also passes
the values to Streamlit. The secret must be non-empty. In Compose, the API and
console share the configured development JWT secret.

### 2. Submit the sample use case

Open the **Submit** page and enter the required fields:

| UI field | Sample value |
|---|---|
| Use case name | `Synthetic retail credit scoring` |
| Business purpose | `Recommend credit limits from synthetic applicant attributes` |
| System type | `ml` |

The remaining required fields are visible on the form, with demo-friendly
defaults that can be changed. Expand **Additional use case details** for
optional scope, dependencies, provider, lifecycle, and agent information.
The assessment-start API accepts `submitter`, `reviewer`, or `auditor`; the
page displays this requirement and checks the role before sending the request.
Click **Start assessment**. The response shows the assessment ID and status;
copy the ID for the next step.

### 3. View assessment progress

Open **Assessment progress**, enter the assessment ID, and click **Refresh
assessment**. The page shows the current workflow status, risk tiers, and
deployment readiness. Expand sections for identification, scores, controls,
evidence findings, unverified items, and methodology/corpus versions. Use
**Load cited assessment report** to view the cited report details. Refresh
again to check a running assessment; the sample credit-scoring case is intended
to take the full path and create a pending human review.

**Where is an in-progress assessment stored?** There is no application
`assessments` table to query. The UI gets the current state from
`GET /assessments/{assessment_id}`; the API currently serves it from
`application.state.assessments` in process memory, keyed by tenant and
assessment ID. The LangGraph state is also checkpointed in PostgreSQL through
the `AsyncPostgresSaver` configured by `CHECKPOINT_DB_URL`, but those internal
checkpoint snapshots are not the supported source for the assessment status
view. An API restart can therefore lose the displayed status even when graph
checkpoint data remains available.

### 4. View the reviewer queue

In the sidebar, keep the same **Tenant UUID**, change **Subject** to
`reviewer@demo.local`, and select **reviewer**. Open **Review queue** and select
a pending item. The summary shows the use case, tiers, and readiness; expand
packet sections for rationales, citations, controls, gaps, unverified items,
and methodology/corpus versions. Citation text loads from its expandable
paragraph control.

The decision form supports **Approve**, **Override**, **Request info**, and
**Reject**. Approval needs no reason. Override requires a reason and a new
residual tier; request-info requires questions for the submitter; rejection
requires a reason. A successful decision removes the item from the pending
queue. Approved and overridden use cases appear on the **AI inventory** page
for reviewers and auditors.

### 5. Try evidence upload

Return to **Submit**, choose a synthetic `.pdf`, `.md`, or `.txt` file, then
click **Upload evidence**. This request requires the `submitter` or `reviewer`
role; the UI blocks other roles and shows the permitted roles. Files must be no
larger than 20 MB. In the current demo, upload uses a fixed use-case ID and
records the file as queued; it is not linked to the assessment ID entered on
**Assessment progress**, and asynchronous evidence indexing is not available
in this workflow.

### 6. Ask a Guidelines question

Open **Guidelines Q&A** as a submitter, reviewer, or auditor. Enter a session
name, such as `development-smoke-test`, and ask:

> What does MAS expect for HIGH-risk AI?

Click **Ask** to see the answer and citation references. Use **Load cited
paragraph** under a citation to display its paragraph text. With the fake
provider, Q&A may return `not found in the Guidelines` if the in-memory Q&A
corpus has not been initialized; this is a current demo limitation, not a UI
input error.

### 7. Check role-based views

The sidebar's **Role** selection controls page navigation. **Submit**,
**Assessment progress**, and **Guidelines Q&A** are available to submitters,
reviewers, and auditors. Evidence upload within **Submit** is limited to
submitters and reviewers. **Review queue** is reviewer-only, while **AI
inventory** is available to reviewers and auditors. Each page states its
required role, and each API request is checked before it is sent; denied
requests show the active role and permitted role(s). The API also enforces its
own role checks and any resulting error is displayed by the UI.

## Query database data by screen and role

The local database schema includes tables for many application records, but
not every console workflow currently writes to those tables. Use the screen
lookup below to distinguish persisted data from the current in-memory demo
behavior. An empty query result does not necessarily mean a screen has no
data: the API may be serving that data from process memory.

### Roles and tenant scope

The demo sidebar creates a development token with a subject, tenant UUID, and
one role. There is no `users` table: the subject and roles are token claims,
not database user records. The current console offers `submitter`, `reviewer`,
and `auditor`; `admin` is a defined API role but is not offered in this
console.

| Screen or action | Roles accepted by the current console/API |
|---|---|
| Submit an assessment; Assessment progress; Guidelines Q&A | `submitter`, `reviewer`, `auditor` |
| Upload evidence on Submit | `submitter`, `reviewer` |
| Review queue and reviewer decisions | `reviewer` |
| AI inventory | `reviewer`, `auditor` |
| Q&A inventory search tool | `reviewer`, `auditor` only |
| Admin settings | No admin console screen is currently provided |

Database tenant isolation uses PostgreSQL row-level security (RLS). For manual
tenant-scoped queries, connect to the same development database as the API and
set the tenant from the verified token claim for the user being investigated.
Do not treat a request/body tenant value or the demo sidebar text as
authorization:

```sql
BEGIN;
SET LOCAL app.tenant_id = '<verified JWT tenant UUID>';
-- Run one or more of the tenant-scoped queries below.
COMMIT;
```

Keep the tenant predicate in queries as shown even though RLS also applies.
Use a non-superuser application/database role when checking RLS behavior;
database superusers can bypass RLS. Never paste `.env` values into a terminal
transcript or support message.

### Screen-to-table map

| Screen/data | Tables to inspect | Current storage behavior |
|---|---|---|
| Submit: use-case details | `use_cases`, `use_case_versions` | The current console sends the submitted payload directly to assessment start; that path does not create these rows. |
| Submit: uploaded evidence | `evidence`, `jobs` | The current upload endpoint returns a queued record held in API process memory; it does not persist the evidence row or job. |
| Assessment progress and report | No application `assessments` table | Status and report data are held in `application.state.assessments`; LangGraph checkpoints are internal resume snapshots, not the supported source for this screen. |
| Review queue and decisions | `review_tasks`, `review_decisions`, `audit_events` | The current queue, decisions, and audit event are held in API process memory; these tables are not populated by this demo route. |
| AI inventory | `inventory_records` | The current inventory endpoint reads process-local state, not this table. |
| Guidelines Q&A: cited paragraph | `corpora`, `guideline_chunks` | Paragraph lookup reads the active corpus from PostgreSQL. Guideline chunks with `tenant_id IS NULL` are shared corpus data. |
| Guidelines Q&A: conversation history | `qa_sessions` | The table exists, but the current `/qa/ask` route keeps its bounded history in API process memory. |
| Auditor/operations: audit and model-call records | `audit_events`, `llm_calls` | These tables are tenant-scoped. The current console has no audit/log browser page. `llm_calls` contains redacted prompts/responses when the gateway has a database session. |
| Tenant configuration (schema-level; no console page) | `tenants`, `methodology_versions` | These hold tenant settings and versioned methodology configuration; no admin settings screen is implemented. |

The following queries show the schema-backed lookup shape. Because several
screen routes are still in-memory, their related queries may return no rows
until those routes are connected to database persistence.

**Submit — latest saved use-case version** (use the actual use-case ID when
known):

```sql
SELECT uc.id AS use_case_id, uc.name, uc.lifecycle_status,
       latest.version, latest.payload, latest.created_at AS version_created_at
FROM use_cases AS uc
LEFT JOIN LATERAL (
    SELECT v.version, v.payload, v.created_at
    FROM use_case_versions AS v
    WHERE v.tenant_id = uc.tenant_id
      AND v.use_case_id = uc.id
    ORDER BY v.version DESC
    LIMIT 1
) AS latest ON true
WHERE uc.tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY uc.updated_at DESC;
```

**Submit — uploaded evidence metadata and processing jobs:**

```sql
SELECT e.id AS evidence_id, e.use_case_id, e.filename, e.content_type,
       e.size_bytes, e.status, e.uploaded_by, e.created_at, e.updated_at
FROM evidence AS e
WHERE e.tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY e.created_at DESC;

SELECT j.id AS job_id, j.kind, j.status, j.attempts, j.max_attempts,
       j.run_at, j.started_at, j.finished_at
FROM jobs AS j
WHERE j.tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY j.created_at DESC;
```

**Assessment progress:** there is no supported SQL query for the current
assessment state. Use `GET /assessments/{assessment_id}` with the user's token.
Do not query LangGraph checkpoint internals as a substitute for the status or
report API.

**Reviewer — pending queue and recorded decisions:**

```sql
SELECT id AS review_task_id, assessment_id, use_case_id, status,
       packet, created_at, updated_at
FROM review_tasks
WHERE tenant_id = current_setting('app.tenant_id')::uuid
  AND status = 'pending'
ORDER BY created_at;

SELECT d.id, d.review_task_id, d.reviewer_subject, d.decision,
       d.reason, d.new_tier, d.created_at
FROM review_decisions AS d
WHERE d.tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY d.created_at DESC;
```

**Reviewer/auditor — inventory versions:**

```sql
SELECT id AS inventory_record_id, use_case_id, assessment_id, version,
       lifecycle_status, review_status, payload, created_at
FROM inventory_records
WHERE tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY created_at DESC, use_case_id, version DESC;
```

**All console roles — active cited guideline paragraph:**

```sql
SELECT c.document_name, c.version AS corpus_version, g.para_ref,
       g.section, g.kind, g.full_text, g.page
FROM guideline_chunks AS g
JOIN corpora AS c ON c.id = g.corpus_id
WHERE c.is_active IS TRUE
  AND g.para_ref = '4.12(a)'
ORDER BY c.retrieved_at DESC
LIMIT 1;
```

**Q&A — saved conversation session, if database persistence is enabled:**

```sql
SELECT session_id, history, created_at, updated_at
FROM qa_sessions
WHERE tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY updated_at DESC;
```

**Auditor/operations — audit events and redacted model-call logs:**

```sql
SELECT id, actor_subject, action, resource_type, resource_id, metadata, created_at
FROM audit_events
WHERE tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY created_at DESC;

SELECT id, assessment_id, node, prompt_name, prompt_version, provider, model,
       status, input_tokens, output_tokens, latency_ms, estimated_cost,
       redacted_prompt, redacted_response, created_at
FROM llm_calls
WHERE tenant_id = current_setting('app.tenant_id')::uuid
ORDER BY created_at DESC;
```

## Port conflicts

The database defaults to host port 5432. If another local service is already
using it, choose an unused port, such as 55432.

For the database-only workflow:

```sh
POSTGRES_PORT=55432 make up
```

For the full stack:

```sh
POSTGRES_PORT=55432 docker compose up --build -d
```

Also update the host-side `DATABASE_URL` and `CHECKPOINT_DB_URL` values in `.env`
to use `localhost:55432`. This is needed by Alembic, a host-run API, and
`scripts/seed_demo.py`. Container-to-container URLs use the Compose service name
`db` and remain on port 5432.

## Quality gates and tests

Run the standard local checks:

```sh
make lint
make type
make test
make eval
```

Or run the standard aggregate target:

```sh
make ci
```

`make test` runs unit tests with fake LLM and embedding providers.
`make eval` runs the fake-provider eval suite and the evaluation runner; the
runner writes a timestamped report under `eval/reports/`.

Integration tests use Testcontainers and require Docker:

```sh
uv run --locked pytest tests/integration
```

The `make ci` target does not invoke `tests/integration`; run the integration
suite separately when verifying database, RLS, or broker behavior.

## Optional observability services

The Compose override starts Prometheus, Tempo, and Grafana alongside the
application:

```sh
docker compose \
  -f docker-compose.yml \
  -f docker-compose.observability.yml \
  up --build -d
```

Local endpoints are Prometheus at <http://127.0.0.1:9090>, Grafana at
<http://127.0.0.1:3000>, and Tempo OTLP receivers on ports 4317 and 4318. The
override adds the services; it does not change application behavior or enable
external tracing credentials.

## Stop services and clean up

Stop the standard Compose stack while preserving the database volume:

```sh
docker compose down
```

For the host-process workflow, stop the API and console with Ctrl+C in their
respective terminals. Leave the host PostgreSQL service running if other local
applications use it.

If you started the observability override, stop that same Compose project with
both files:

```sh
docker compose \
  -f docker-compose.yml \
  -f docker-compose.observability.yml \
  down
```

To delete the local database volume as well, run `docker compose down --volumes`
only when you intentionally want to erase local development data.

## Troubleshooting

- **Docker commands cannot connect:** start Docker Engine and retry `docker info`;
  this is not needed for Option A.
- **Database port is occupied:** use the port-conflict steps above, and ensure
  host-side database URLs in `.env` match the selected port.
- **Database connection refused:** check `docker compose ps` and wait for the
  database health check, or run `pg_isready` for a host PostgreSQL server,
  before running migrations or seed scripts.
- **API migration/startup fails:** inspect `docker compose logs api` for the
  full Compose workflow, or verify `DATABASE_URL` and `CHECKPOINT_DB_URL` in
  `.env` for a host-run API. Do not print or share the `.env` contents.
- **Unauthorized requests from a host-run console:** ensure a non-empty
  `JWT_SECRET` is configured in `.env`, start both processes from the
  repository root (or pass `.env` to the process), and restart both. The
  console and API use the same settings loader; never paste or print the
  secret.
- **Unexpected model-provider access:** confirm both providers are set to
  `fake` in `.env`; fake providers are the default verification configuration.
