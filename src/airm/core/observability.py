from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram
from sqlalchemy.ext.asyncio import AsyncEngine

API_REQUEST_SECONDS = Histogram(
    "airm_api_request_seconds",
    "API request latency",
    ["method", "route", "status"],
)
GRAPH_NODE_SECONDS = Histogram(
    "airm_graph_node_seconds",
    "LangGraph node latency",
    ["tenant_hash", "node"],
)
LLM_REQUEST_SECONDS = Histogram(
    "airm_llm_request_seconds",
    "LLM request latency",
    ["tenant_hash", "model", "node"],
)
LLM_TOKENS = Counter(
    "airm_llm_tokens_total",
    "Estimated LLM tokens",
    ["tenant_hash", "model", "kind"],
)
ASSESSMENT_COST_USD = Counter(
    "airm_assessment_cost_usd_total",
    "Estimated assessment cost in USD",
    ["tenant_hash"],
)
OVERRIDE_RATE = Counter(
    "airm_review_overrides_total",
    "Reviewer override decisions",
    ["tenant_hash"],
)
VERIFIER_FAILURES = Counter(
    "airm_verifier_failures_total",
    "Verification failures",
    ["tenant_hash"],
)
QUEUE_DEPTH = Histogram(
    "airm_worker_queue_depth",
    "Worker queue depth",
)
QUEUE_AGE_SECONDS = Histogram(
    "airm_worker_queue_age_seconds",
    "Worker queued job age",
)


def tenant_hash(tenant_id: object) -> str:
    return hashlib.sha256(str(tenant_id).encode("utf-8")).hexdigest()[:12]


def configure_otel(*, service_name: str = "airm-copilot") -> trace.Tracer:
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)


def instrument_app(app: FastAPI, engine: AsyncEngine | None = None) -> None:
    FastAPIInstrumentor().instrument_app(app)
    if engine is not None:
        SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


@contextmanager
def manual_span(name: str, **attributes: object) -> Iterator[trace.Span]:
    tracer = trace.get_tracer("airm-copilot")
    with tracer.start_as_current_span(name) as span:
        for key, value in attributes.items():
            span.set_attribute(key, str(value))
        yield span
