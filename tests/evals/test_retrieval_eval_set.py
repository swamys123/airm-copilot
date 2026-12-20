from __future__ import annotations

from pathlib import Path

import yaml

from airm.corpus.refs import extract_references

EVAL_PATH = Path("eval/golden/retrieval_queries.yaml")


def test_retrieval_eval_set_has_at_least_30_queries() -> None:
    queries = yaml.safe_load(EVAL_PATH.read_text(encoding="utf-8"))
    assert isinstance(queries, list)
    assert len(queries) >= 30


def test_reference_queries_extract_expected_paragraph() -> None:
    queries = yaml.safe_load(EVAL_PATH.read_text(encoding="utf-8"))
    reference_queries = [item for item in queries if extract_references(item["query"])]

    assert reference_queries
    for item in reference_queries:
        assert item["expected"] in extract_references(item["query"])
