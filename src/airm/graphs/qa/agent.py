from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from typing import Any, cast
from uuid import UUID

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI

from airm.core.config import Settings
from airm.graphs.qa.tools import QAToolContext, build_qa_tools

QA_SYSTEM_PROMPT = (
    "You answer questions only from retrieved MAS Guidelines text. "
    "Every substantive claim must cite a para_ref. "
    "If retrieval contains no relevant paragraph, answer exactly "
    "'not found in the Guidelines'. "
    "You have no write tools and must not invent policy."
)


class FakeQAModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "fake-qa"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        tool_results = [message for message in messages if isinstance(message, ToolMessage)]
        if not tool_results:
            last = messages[-1].content if messages else ""
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "search_guidelines",
                                    "args": {"query": str(last), "k": 5},
                                    "id": "qa-search",
                                    "type": "tool_call",
                                }
                            ],
                        )
                    )
                ]
            )

        try:
            matches = json.loads(str(tool_results[-1].content))
        except json.JSONDecodeError:
            matches = []
        if not isinstance(matches, list) or not matches:
            content = "not found in the Guidelines"
        else:
            first = matches[0]
            para_ref = str(first.get("para_ref", ""))
            text = str(first.get("text", "")).strip()
            content = f"{text} [{para_ref}]"
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Any | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[Any, AIMessage]:
        return self

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> Iterator[Any]:
        raise NotImplementedError


def create_qa_agent(
    *,
    settings: Settings,
    tenant_id: UUID,
    roles: frozenset[str],
    corpus_chunks: tuple[dict[str, object], ...] = (),
    session: Any = None,
) -> Any:
    context = QAToolContext(
        tenant_id=tenant_id,
        roles=roles,
        session=session,
        corpus_chunks=corpus_chunks,
    )
    tools = build_qa_tools(context)
    if settings.llm_provider == "fake":
        model: BaseChatModel = FakeQAModel()
    else:
        model = ChatOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            timeout=60,
        )
    return create_agent(
        model=model,
        tools=tools,
        system_prompt=QA_SYSTEM_PROMPT,
        middleware=cast(
            Any,
            [
                ToolCallLimitMiddleware(thread_limit=4, run_limit=2),
                ModelCallLimitMiddleware(thread_limit=6, run_limit=4, exit_behavior="end"),
            ],
        ),
        name="guidelines_qa",
    )
