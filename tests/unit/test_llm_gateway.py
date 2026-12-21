from __future__ import annotations

from typing import cast
from uuid import UUID

import pytest
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from airm.core.config import Settings
from airm.db.models import LLMCall
from airm.llm.fakes import FakeChatProvider
from airm.llm.gateway import LLMDisabledError, LLMGateway
from airm.llm.redaction import redact_pii


class FakeOutput(BaseModel):
    answer: str
    citations: list[str] = []


class FakeSession:
    def __init__(self) -> None:
        self.rows: list[object] = []

    def add(self, row: object) -> None:
        self.rows.append(row)

    async def flush(self) -> None:
        return None


def test_redacts_synthetic_personal_data() -> None:
    text = "Contact S1234567D at +65 9123 4567 or person@example.com, card 1234567890123456"
    redacted = redact_pii(text)

    assert "S1234567D" not in redacted
    assert "9123 4567" not in redacted
    assert "person@example.com" not in redacted
    assert "1234567890123456" not in redacted
    assert "[REDACTED_NRIC]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_DIGITS]" in redacted


@pytest.mark.asyncio
async def test_kill_switch_blocks_provider_without_call() -> None:
    provider = FakeChatProvider(mode="ok")
    settings = Settings(ENV="test", AI_KILL_SWITCH=True)
    gateway: LLMGateway[FakeOutput] = LLMGateway(provider, settings=settings)

    with pytest.raises(LLMDisabledError, match="AI disabled"):
        await gateway.invoke(
            "synthetic prompt",
            FakeOutput,
            tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
        )


@pytest.mark.asyncio
async def test_tenant_kill_switch_blocks_provider() -> None:
    gateway: LLMGateway[FakeOutput] = LLMGateway(
        FakeChatProvider(mode="ok"),
        settings=Settings(ENV="test"),
    )

    with pytest.raises(LLMDisabledError, match="AI disabled"):
        await gateway.invoke(
            "synthetic prompt",
            FakeOutput,
            tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
            tenant_kill_switch=True,
        )


@pytest.mark.asyncio
async def test_fake_provider_is_deterministic_and_redacts_gateway_prompt() -> None:
    provider = FakeChatProvider(mode="ok")
    gateway: LLMGateway[FakeOutput] = LLMGateway(
        provider,
        settings=Settings(ENV="test"),
        timeout_seconds=1.0,
        max_attempts=1,
    )

    output = await gateway.invoke(
        "S1234567D asks about person@example.com",
        FakeOutput,
        tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
    )

    assert "S1234567D" not in output.answer
    assert output.answer


@pytest.mark.asyncio
async def test_fake_provider_hallucination_mode_and_bounded_retry() -> None:
    provider = FakeChatProvider(mode="fail_n_times", failures_remaining=2)
    gateway: LLMGateway[FakeOutput] = LLMGateway(
        provider,
        settings=Settings(ENV="test"),
        timeout_seconds=1.0,
        max_attempts=3,
    )

    output = await gateway.invoke(
        "Use the assessment prompt",
        FakeOutput,
        tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
    )

    assert output.answer


@pytest.mark.asyncio
async def test_gateway_writes_only_redacted_prompt_to_call_log() -> None:
    session = FakeSession()
    gateway: LLMGateway[FakeOutput] = LLMGateway(
        FakeChatProvider(mode="ok"),
        settings=Settings(ENV="test"),
        session=cast(AsyncSession, session),
        max_attempts=1,
    )

    await gateway.invoke(
        "S1234567D person@example.com",
        FakeOutput,
        tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
    )

    assert len(session.rows) == 1
    row = cast(LLMCall, session.rows[0])
    assert "S1234567D" not in row.redacted_prompt
    assert "person@example.com" not in row.redacted_prompt
