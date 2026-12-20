from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pymupdf

from airm.corpus.chunker import chunk_paragraphs
from airm.corpus.parser import parse_corpus_pdf


def _write_synthetic_pdf(path: Path) -> None:
    document = cast(Any, pymupdf.open())  # type: ignore[no-untyped-call]
    page = document.new_page(width=595, height=842)
    page.insert_text((72, 36), "7 OCTOBER 2026 | 1", fontsize=9)
    page.insert_text((72, 72), "GUIDELINES ON ARTIFICIAL INTELLIGENCE RISK MANAGEMENT", fontsize=12)
    page.insert_text((72, 110), "4. GOVERNANCE", fontsize=14)
    page.insert_text((72, 150), "4.12. Boards should oversee AI.", fontsize=11)
    page.insert_text((72, 190), "(a) Review governance.", fontsize=11)
    page.insert_text((72, 230), "(b) Monitor incidents.", fontsize=11)
    page.insert_text((72, 270), "(c) Maintain accountability.", fontsize=11)
    page.insert_text((72, 700), "25  Agent guardrails require oversight.", fontsize=7)
    document.save(path)
    document.close()


def test_parser_extracts_parent_children_and_footnote(tmp_path: Path) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    _write_synthetic_pdf(pdf_path)

    paragraphs = parse_corpus_pdf(pdf_path)

    parent = next(item for item in paragraphs if item.para_ref == "4.12")
    assert parent.kind == "paragraph"
    assert parent.text == "Boards should oversee AI."
    assert parent.section == "4"

    children = [item for item in paragraphs if item.parent_ref == "4.12"]
    assert [item.para_ref for item in children if item.kind == "subitem"] == [
        "4.12(a)",
        "4.12(b)",
        "4.12(c)",
    ]

    footnote = next(item for item in paragraphs if item.para_ref == "fn:25")
    assert footnote.kind == "footnote"
    assert footnote.text == "Agent guardrails require oversight."

    chunks = chunk_paragraphs(paragraphs)
    parent_chunk = next(item for item in chunks if item.para_ref == "4.12")
    assert "Review governance." in parent_chunk.full_text
    assert "Monitor incidents." in parent_chunk.full_text
    assert "Maintain accountability." in parent_chunk.full_text
