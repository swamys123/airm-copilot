# Local development and verification

This guide covers a host-process workflow using either a local PostgreSQL
server or a Compose-managed database, the full Compose demo, and the project's
quality checks. Docker is optional when using host PostgreSQL. Use synthetic
data only. The application is decision support; it does not replace the
designated control function or provide legal advice.

## Prerequisites

- Git
- Python 3.12
- [`uv`](https://docs.astral.sh/uv/) for locked dependency installation and
  command execution
- Internet access for initial dependency downloads; corpus fetching and
  container-image downloads are only needed when those workflows are selected

For the no-container workflow, install PostgreSQL 16 with the `pgvector`
extension on the host. Docker Engine and the Compose plugin are needed only for
the Compose workflows below.

Confirm the tools for the workflow you plan to use:

```sh
python3 --version
uv --version
pg_isready --host 127.0.0.1 --port 5432
```

For Compose workflows, also check:

```sh
docker compose version
docker info
```

## Install and configure

1. Install the project and development dependencies:

   ```sh
   uv sync --locked --all-groups
   ```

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

3. If there is no active Guidelines corpus in this database, fetch and load the
   public MAS corpus. The fake embedding provider keeps this step offline-safe:

   ```sh
   uv run --locked python scripts/fetch_corpus.py
   EMBEDDING_PROVIDER=fake uv run --locked python scripts/load_corpus.py --batch-size 256
   ```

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
   press Enter to continue.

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
- **Unauthorized requests from a host-run console:** ensure `JWT_SECRET` is
  configured identically for the host API and console, then restart both.
- **Unexpected model-provider access:** confirm both providers are set to
  `fake` in `.env`; fake providers are the default verification configuration.
