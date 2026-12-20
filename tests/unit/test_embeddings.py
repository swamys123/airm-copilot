from __future__ import annotations

from airm.corpus.embeddings import FakeEmbeddingProvider


def test_fake_embeddings_are_deterministic_and_normalized() -> None:
    provider = FakeEmbeddingProvider(dimension=768)

    first = provider.embed(["5.19 governance requirements"])
    second = provider.embed(["5.19 governance requirements"])

    assert first == second
    assert len(first[0]) == 768
    norm = sum(value * value for value in first[0]) ** 0.5
    assert abs(norm - 1.0) < 1e-6
