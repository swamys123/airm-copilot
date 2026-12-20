from __future__ import annotations

from pathlib import Path

import pytest

from airm.corpus.parser import parse_corpus_pdf

PDF_PATHS = tuple(Path("data/corpus").glob("*.pdf"))

EXPECTED_TOP_COUNTS = {
    "1": 12,
    "2": 5,
    "3": 6,
    "4": 13,
    "5": 26,
    "6": 3,
}


@pytest.mark.skipif(not PDF_PATHS, reason="Official MAS PDF not present")
def test_real_corpus_golden_structure() -> None:
    assert len(PDF_PATHS) == 1, f"Expected one corpus PDF, found {len(PDF_PATHS)}"
    paragraphs = parse_corpus_pdf(PDF_PATHS[0])
    top_level = [
        item
        for item in paragraphs
        if item.kind == "paragraph" and item.para_ref[0].isdigit() and "." in item.para_ref
    ]

    assert len(top_level) == 65
    counts: dict[str, int] = {}
    for item in top_level:
        section = item.para_ref.split(".", maxsplit=1)[0]
        counts[section] = counts.get(section, 0) + 1
    assert counts == EXPECTED_TOP_COUNTS

    para_refs = {item.para_ref for item in paragraphs}
    assert {"4.12(a)", "4.12(b)", "4.12(c)"}.issubset(para_refs)
    assert {f"5.19({letter})" for letter in "abcdef"}.issubset(para_refs)
