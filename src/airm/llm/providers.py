from __future__ import annotations

from typing import Protocol, TypeVar

from langchain_openai import ChatOpenAI
from pydantic import BaseModel

OutputT = TypeVar("OutputT", bound=BaseModel)


class ChatProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    async def generate(self, prompt: str, response_model: type[OutputT]) -> OutputT: ...


class OpenRouterChatProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout_seconds: float = 60.0,
    ) -> None:
        self.name = "openrouter"
        self.model_name = model
        self._chat = ChatOpenAI(
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=timeout_seconds,
        )

    async def generate(self, prompt: str, response_model: type[OutputT]) -> OutputT:
        structured = self._chat.with_structured_output(response_model)
        result = await structured.ainvoke(prompt)
        if isinstance(result, response_model):
            return result
        return response_model.model_validate(result)
