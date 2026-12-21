# AIRM Copilot

A decision-support assistant for registering AI use cases, assessing risk
materiality and controls, collecting evidence, routing decisions for human
review, and maintaining an auditable AI inventory. It uses cited retrieval
against public regulatory text and synthetic demo data.

## Quick start

The quickest way to run the local demo is with Docker Compose. Install Python
3.12, [`uv`](https://docs.astral.sh/uv/), Docker Engine, and the Docker Compose
plugin first.

```sh
uv sync --locked --all-groups
cp .env.example .env
docker compose up --build -d
uv run --locked python scripts/seed_demo.py
curl --fail http://127.0.0.1:8000/health
```

Open the console at <http://127.0.0.1:8501>. The development configuration uses
fake LLM and embedding providers by default. Keep `.env` local; do not use
production data or credentials in this demo.

For detailed setup and configuration, a host-run API, Compose database,
verification commands, optional observability, port-conflict handling, and
cleanup, see the [local development guide](docs/DEVELOPMENT.md).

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

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for component boundaries and
[docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) for the phase plan. Current
progress is tracked in [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

## Verification

```sh
make ci
```

This runs linting, strict type checking, unit tests, and fake-provider evals.
Integration tests using Testcontainers are run separately; see the
[developer guide](docs/DEVELOPMENT.md#quality-gates-and-tests).

## Limitations

AIRM Copilot is decision support only. It does not replace a designated control
function and does not provide legal advice. The console and Compose stack are
for local development and demonstration, not production authentication or
deployment.
