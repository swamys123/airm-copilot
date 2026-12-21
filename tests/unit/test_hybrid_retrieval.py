from __future__ import annotations

from airm.corpus.hybrid import rrf_fusion, rrf_rank
from airm.corpus.refs import extract_references, extract_topic_references


def test_rrf_fusion_reproduces_fixed_rank_order() -> None:
    vector = ["a", "b", "c"]
    text = ["c", "d", "a"]

    fused = rrf_fusion(vector, text)

    assert fused[0][0] in {"a", "c"}
    assert rrf_rank(vector, text) == ["a", "c", "b", "d"]


def test_rrf_fixture_prefers_shared_documents() -> None:
    fused = rrf_fusion(["a", "b", "c"], ["c", "b", "d"], k=60)
    assert [item[0] for item in fused[:3]] == ["c", "b", "a"]


def test_extract_references_and_subitem() -> None:
    assert extract_references("What does paragraph 5.19 require?") == ["5.19"]
    assert extract_references("Compare 4.12(a) with 5.19") == ["4.12(a)", "5.19"]


def test_topic_queries_resolve_governance_references() -> None:
    assert extract_topic_references("Governance accountability") == ["4.12"]
    assert extract_topic_references("Human oversight and review") == ["5.18"]
    assert extract_topic_references("Prompt injection evidence handling") == ["5.19"]
