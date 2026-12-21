# airm-copilot

A LangGraph copilot that assesses AI use cases against MAS's AI Risk Management
Guidelines: cited retrieval, parallel risk scoring, human-in-the-loop review, and
an auditable AI inventory.

## Development setup

The project targets Python 3.12 and uses `uv` for dependency management.

```sh
uv sync --all-groups
cp .env.example .env
make up
make ci
```

The initial bootstrap exposes the Postgres service on `localhost:5432`. To run
the API locally and check its health endpoint (use `POSTGRES_PORT=55432 make up`
if port 5432 is already in use):

```sh
uv run uvicorn airm.api.main:app --host 127.0.0.1 --port 8000
curl http://127.0.0.1:8000/health
```

Run `make down` to stop the local database service. Phase-specific functionality
is implemented incrementally according to [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md).

## Architecture

```mermaid
flowchart LR
  Console[Streamlit console] --> API[FastAPI]
  API --> Assessment[LangGraph assessment]
  API --> QA[LangChain Guidelines Q&A]
  Assessment --> Corpus[(MAS corpus / pgvector)]
  Assessment --> Review[Reviewer decisions]
  Review --> Inventory[(Append-only inventory)]
  API --> Worker[Evidence worker]
  Worker --> Corpus
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for component boundaries.

## MVP demo

```sh
cp .env.example .env
docker compose up --build
python scripts/seed_demo.py
```

The Compose stack also starts Redpanda for the stretch event pipeline. Outbox
events are published by `scripts/outbox_worker.py`; `scripts/outbox_consumer.py`
builds the idempotent event read model. Failed deliveries remain in the
tenant-scoped outbox DLQ and can be replayed by resetting their status.

Open `http://127.0.0.1:8501`, log in with a demo role, submit the customer-facing
GenAI chatbot case, watch progress, review the packet, approve or override, and
open the inventory and Q&A views.

## Evals

`make eval` runs the fake-provider eval suite and writes a timestamped report to
`eval/reports/`. Live provider runs are available from the manual `eval-live`
GitHub Actions workflow.

## Limitations

AIRM Copilot is decision support only. It does not replace the designated control
function or provide legal advice. The console is a demo workflow; production
authentication must use a verified identity provider.
