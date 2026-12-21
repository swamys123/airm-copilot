from __future__ import annotations

import asyncio
import hashlib
import random
import time
from typing import Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from airm.core.config import Settings, get_settings
from airm.core.killswitch import is_ai_disabled
from airm.core.observability import (
    ASSESSMENT_COST_USD,
    LLM_REQUEST_SECONDS,
    LLM_TOKENS,
    manual_span,
    tenant_hash,
)
from airm.db.models import LLMCall
from airm.llm.providers import ChatProvider
from airm.llm.redaction import redact_pii

OutputT = TypeVar("OutputT", bound=BaseModel)


class LLMDisabledError(RuntimeError):
    pass


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int = 3, reset_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self.opened_at is None:
            return False
        if time.monotonic() - self.opened_at >= self.reset_seconds:
            self.opened_at = None
            self.failures = 0
            return False
        return True

    def record_success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = time.monotonic()


class LLMGateway[OutputT: BaseModel]:
    def __init__(
        self,
        provider: ChatProvider,
        *,
        settings: Settings | None = None,
        session: AsyncSession | None = None,
        timeout_seconds: float = 60.0,
        max_attempts: int = 3,
        circuit: CircuitBreaker | None = None,
    ) -> None:
        self.provider = provider
        self.settings = settings or get_settings()
        self.session = session
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.circuit = circuit or CircuitBreaker()

    async def invoke(
        self,
        prompt: str,
        response_model: type[OutputT],
        *,
        tenant_id: UUID,
        node: str = "llm",
        prompt_name: str = "inline",
        prompt_version: str = "v1",
        assessment_id: UUID | None = None,
        tenant_kill_switch: bool = False,
    ) -> OutputT:
        if is_ai_disabled(self.settings, tenant_kill_switch):
            raise LLMDisabledError("AI disabled by environment or tenant kill switch")
        if self.circuit.is_open:
            raise RuntimeError("LLM circuit breaker is open")

        redacted_prompt = redact_pii(prompt)
        started = time.monotonic()
        last_error: Exception | None = None
        output: OutputT | None = None
        for attempt in range(self.max_attempts):
            try:
                with manual_span(
                    "llm.invoke",
                    tenant_hash=tenant_hash(tenant_id),
                    node=node,
                    model=getattr(self.provider, "model_name", "unknown"),
                ):
                    output = await asyncio.wait_for(
                        self.provider.generate(redacted_prompt, response_model),
                        timeout=self.timeout_seconds,
                    )
                break
            except Exception as exc:
                last_error = exc
                if attempt + 1 < self.max_attempts:
                    await asyncio.sleep((2**attempt) + random.uniform(0.0, 0.25))

        latency_ms = max(0, round((time.monotonic() - started) * 1000))
        model_name = getattr(self.provider, "model_name", "unknown")
        tenant_key = tenant_hash(tenant_id)
        LLM_REQUEST_SECONDS.labels(tenant_key, model_name, node).observe(latency_ms / 1000)
        input_tokens = max(1, len(redacted_prompt) // 4)
        output_tokens = max(1, len(output.model_dump_json()) // 4) if output is not None else 0
        if output is not None:
            LLM_TOKENS.labels(tenant_key, model_name, "input").inc(input_tokens)
            LLM_TOKENS.labels(tenant_key, model_name, "output").inc(output_tokens)
            cost_usd = (
                input_tokens * self.settings.input_cost_per_million_usd / 1_000_000
                + output_tokens * self.settings.output_cost_per_million_usd / 1_000_000
            )
            ASSESSMENT_COST_USD.labels(tenant_key).inc(cost_usd)
        if output is None:
            self.circuit.record_failure()
            await self._log_call(
                tenant_id=tenant_id,
                assessment_id=assessment_id,
                node=node,
                prompt_name=prompt_name,
                prompt_version=prompt_version,
                redacted_prompt=redacted_prompt,
                redacted_response="",
                status="failed",
                latency_ms=latency_ms,
                error=str(last_error or "LLM call failed"),
            )
            raise RuntimeError("LLM call failed after bounded retries") from last_error

        self.circuit.record_success()
        redacted_response = redact_pii(output.model_dump_json())
        await self._log_call(
            tenant_id=tenant_id,
            assessment_id=assessment_id,
            node=node,
            prompt_name=prompt_name,
            prompt_version=prompt_version,
            redacted_prompt=redacted_prompt,
            redacted_response=redacted_response,
            status="success",
            latency_ms=latency_ms,
        )
        return output

    async def generate(
        self,
        prompt: str,
        response_model: type[OutputT],
        **kwargs: object,
    ) -> OutputT:
        tenant_id = kwargs.pop("tenant_id")
        if not isinstance(tenant_id, UUID):
            tenant_id = UUID(str(tenant_id))
        assessment_id = kwargs.pop("assessment_id", None)
        if assessment_id is not None and not isinstance(assessment_id, UUID):
            assessment_id = UUID(str(assessment_id))
        node = str(kwargs.pop("node", "llm"))
        prompt_name = str(kwargs.pop("prompt_name", "inline"))
        prompt_version = str(kwargs.pop("prompt_version", "v1"))
        tenant_kill_switch = bool(kwargs.pop("tenant_kill_switch", False))
        return await self.invoke(
            prompt,
            response_model,
            tenant_id=tenant_id,
            assessment_id=assessment_id if isinstance(assessment_id, UUID) else None,
            node=node,
            prompt_name=prompt_name,
            prompt_version=prompt_version,
            tenant_kill_switch=tenant_kill_switch,
        )

    async def chat(
        self,
        prompt: str,
        response_model: type[OutputT],
        **kwargs: object,
    ) -> OutputT:
        return await self.generate(prompt, response_model, **kwargs)

    async def _log_call(
        self,
        *,
        tenant_id: UUID,
        assessment_id: UUID | None,
        node: str,
        prompt_name: str,
        prompt_version: str,
        redacted_prompt: str,
        redacted_response: str,
        status: Literal["success", "failed"],
        latency_ms: int,
        error: str | None = None,
    ) -> None:
        if self.session is None:
            return
        prompt_hash = hashlib.sha256(redacted_prompt.encode("utf-8")).hexdigest()
        row = LLMCall(
            tenant_id=tenant_id,
            node=node,
            prompt_name=prompt_name,
            prompt_version=prompt_version,
            provider=getattr(self.provider, "name", "unknown"),
            model=getattr(self.provider, "model_name", "unknown"),
            status=status,
            latency_ms=latency_ms,
            redacted_prompt=redacted_prompt,
            redacted_response=redacted_response,
            prompt_hash=prompt_hash,
            assessment_id=assessment_id,
            input_tokens=None,
            output_tokens=None,
            estimated_cost=0.0,
            error=error,
        )
        self.session.add(row)
        await self.session.flush()
