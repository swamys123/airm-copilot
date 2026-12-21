from __future__ import annotations

from enum import Enum
from typing import Literal, TypeVar

from pydantic import BaseModel

OutputT = TypeVar("OutputT", bound=BaseModel)


class FakeChatProvider:
    def __init__(
        self,
        *,
        mode: Literal["ok", "fail_n_times", "hallucinate_citation"] = "ok",
        failures_remaining: int = 0,
        fixtures: dict[str, object] | None = None,
    ) -> None:
        self.name = "fake"
        self.model_name = "deterministic-fake"
        self.mode = mode
        self.failures_remaining = failures_remaining
        self.fixtures = fixtures or {}

    async def generate(self, prompt: str, response_model: type[OutputT]) -> OutputT:
        if self.mode == "fail_n_times" and self.failures_remaining > 0:
            self.failures_remaining -= 1
            raise RuntimeError("scripted provider failure")

        lowered = prompt.lower()
        values: dict[str, object] = {}
        for name, field in response_model.model_fields.items():
            if name in self.fixtures:
                values[name] = self.fixtures[name]
                continue
            annotation = str(field.annotation)
            if "bool" in annotation:
                values[name] = True
            elif "int" in annotation:
                values[name] = 1
            elif "float" in annotation:
                values[name] = 1.0
            elif "list" in annotation:
                if self.mode == "hallucinate_citation" and "citation" in name:
                    values[name] = ["9.99"]
                else:
                    values[name] = []
            elif "dict" in annotation:
                values[name] = {}
            elif "str" in annotation:
                if "citation" in name or "reference" in name:
                    values[name] = "9.99" if self.mode == "hallucinate_citation" else "4.12"
                elif "status" in name:
                    values[name] = "ok"
                elif "answer" in name or "summary" in name:
                    values[name] = "Deterministic fake response for: " + prompt[:120]
                else:
                    values[name] = "ok" if "ok" in lowered or not lowered else "deterministic"
            elif isinstance(field.annotation, type) and issubclass(field.annotation, Enum):
                values[name] = next(iter(field.annotation))
            else:
                values[name] = None
        return response_model.model_validate(values)
