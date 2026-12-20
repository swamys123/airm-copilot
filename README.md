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
