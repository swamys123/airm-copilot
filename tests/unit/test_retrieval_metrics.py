from __future__ import annotations

from scripts.evaluate_retrieval import calculate_metrics


def test_retrieval_metrics_satisfy_recall_threshold_fixture() -> None:
    metrics = calculate_metrics(
        [
            ("one", "1.1", 1),
            ("two", "2.3", 2),
            ("three", "3.2", 6),
        ]
    )

    assert metrics["recall_at_5"] == 2.0 / 3.0
    assert metrics["mrr"] > 0.0
    assert metrics["ndcg"] > 0.0
