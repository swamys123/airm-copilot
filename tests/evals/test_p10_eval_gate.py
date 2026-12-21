from __future__ import annotations

import json
from pathlib import Path


def test_p10_fake_eval_baseline_and_report_contract() -> None:
    baseline_path = Path("eval/baseline.json")
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    assert baseline["retrieval_recall_at_5"] >= 0.90
    assert baseline["qa_groundedness"] >= 0.90
    assert baseline["qa_not_found_accuracy"] >= 1.00
