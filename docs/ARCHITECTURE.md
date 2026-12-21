# AIRM Copilot Architecture

## Runtime flow

```mermaid
flowchart TD
  U[Submitter / reviewer / auditor] --> C[Streamlit console]
  C --> A[FastAPI]
  A --> G[LangGraph assessment]
  G --> R[Retrieval nodes]
  R --> P[(pgvector corpus)]
  G --> M[Deterministic rubric]
  G --> V[Evidence verification]
  G --> H[Human review interrupt]
  H --> I[(Inventory)]
  A --> Q[LangChain create_agent Q&A]
  Q --> P
  W[Postgres worker] --> P
  A --> O[Prometheus / OTel]
```

## Boundaries

- API routers delegate business behavior to services.
- Assessment graph state is typed and checkpoints use LangGraph.
- Risk tiers and readiness are deterministic in `airm/domain`.
- LLM calls use the redacting, retrying gateway.
- Guideline and inventory tools are read-only and tenant-scoped.
- Audit and inventory records are append-oriented.

## Demo run

Use the two-tenant seed, demo users, and synthetic use-case corpus for local
validation. External model calls remain disabled unless the provider
configuration and kill switch permit them.
