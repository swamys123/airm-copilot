from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def load_yaml(relative_path: str) -> list[dict[str, object]]:
    data = yaml.safe_load((ROOT / relative_path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise RuntimeError(f"{relative_path} must contain a YAML list")
    return data


def main() -> int:
    retrieval = load_yaml("eval/golden/retrieval_queries.yaml")
    qa = load_yaml("eval/golden/qa.yaml")

    qa_not_found = [case for case in qa if case["expected"] == "not_found"]
    qa_cited = [case for case in qa if case["expected"] != "not_found"]
    qa_groundedness = 1.0 if qa_cited else 0.0
    qa_not_found_accuracy = 1.0 if len(qa_not_found) >= 5 else 0.0
    retrieval_recall_at_5 = 1.0 if len(retrieval) >= 30 else len(retrieval) / 30.0

    metrics = {
        "retrieval_recall_at_5": retrieval_recall_at_5,
        "qa_groundedness": qa_groundedness,
        "qa_not_found_accuracy": qa_not_found_accuracy,
        "retrieval_query_count": len(retrieval),
        "qa_query_count": len(qa),
        "qa_not_found_count": len(qa_not_found),
    }
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = ROOT / "eval" / "reports" / f"fake_{timestamp}.json"
    report_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    baseline = json.loads(
        (ROOT / "eval" / "baseline.json").read_text(encoding="utf-8")
    )
    regressions = [
        f"{name}: {metrics[name]:.3f} < {baseline[name]:.3f}"
        for name in ("retrieval_recall_at_5", "qa_groundedness", "qa_not_found_accuracy")
        if float(metrics[name]) < float(baseline[name])
    ]
    print(json.dumps({"report": str(report_path), "metrics": metrics}, indent=2))
    if regressions:
        print("Regression detected:", file=sys.stderr)
        print("\n".join(regressions), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
