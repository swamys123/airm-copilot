from __future__ import annotations

import hashlib
import math
from typing import Protocol


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbeddingProvider:
    def __init__(self, dimension: int = 768) -> None:
        if dimension <= 0:
            raise ValueError("Embedding dimension must be positive")
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        embeddings: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            values = [
                ((digest[index % len(digest)] / 255.0) * 2.0 - 1.0)
                for index in range(self.dimension)
            ]
            norm = math.sqrt(sum(value * value for value in values))
            embeddings.append([value / norm for value in values])
        return embeddings


class GeminiEmbeddingProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int = 768,
    ) -> None:
        if not api_key:
            raise ValueError("Gemini API key is required")
        if not model:
            raise ValueError("Gemini embedding model is required")
        if dimension <= 0:
            raise ValueError("Embedding dimension must be positive")
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        self._provider = GoogleGenerativeAIEmbeddings(
            model=model,
            google_api_key=api_key,
            output_dimensionality=dimension,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._provider.embed_documents(texts)
