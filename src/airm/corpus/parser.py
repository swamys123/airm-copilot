from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

SECTION_RE = re.compile(r"^(\d{1,2})\.\s+[A-Z]")
TOP_PARAGRAPH_RE = re.compile(r"^(\d{1,2}\.\d{1,2})\.\s+")
SUBITEM_RE = re.compile(r"^\(([a-z])\)\s+")
FOOTNOTE_RE = re.compile(r"^(\d+)\s+")
HEADER_RE = re.compile(r"^7 OCTOBER 2026\s*\|\s*\d+\s*$", re.IGNORECASE)
DOCUMENT_TITLE_RE = re.compile(r"^GUIDELINES ON .*AI RISK MANAGEMENT", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedParagraph:
    para_ref: str
    parent_ref: str | None
    section: str
    kind: str
    text: str
    page: int


@dataclass(frozen=True)
class _TextLine:
    text: str
    font_size: float
    y0: float
    y1: float


def _clean_line(text: str) -> str:
    return " ".join(text.strip().split())


def _extract_lines(pdf_path: Path) -> list[tuple[int, float, float, float, str]]:
    lines: list[tuple[int, float, float, float, str]] = []
    with pymupdf.open(pdf_path) as document:  # type: ignore[no-untyped-call]
        for page_number, page in enumerate(document, start=1):
            page_dict = page.get_text("dict")
            page_sizes = [
                float(span["size"])
                for block in page_dict["blocks"]
                if "lines" in block
                for line in block["lines"]
                for span in line["spans"]
                if span["text"].strip()
            ]
            median_size = sorted(page_sizes)[len(page_sizes) // 2] if page_sizes else 12.0
            for block in page_dict["blocks"]:
                if "lines" not in block:
                    continue
                for line in block["lines"]:
                    text_parts = [
                        str(span["text"]).strip() for span in line["spans"] if span["text"].strip()
                    ]
                    if not text_parts:
                        continue
                    text = _clean_line(" ".join(text_parts))
                    bbox = line["bbox"]
                    average_size = sum(
                        float(span["size"]) for span in line["spans"] if span["text"].strip()
                    ) / max(
                        sum(1 for span in line["spans"] if span["text"].strip()),
                        1,
                    )
                    relative_size = average_size / median_size
                    lines.append(
                        (
                            page_number,
                            float(bbox[1]),
                            float(bbox[3]),
                            relative_size,
                            text,
                        )
                    )
    return lines


def parse_corpus_pdf(pdf_path: str | Path) -> list[ParsedParagraph]:
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(path)

    paragraphs: list[ParsedParagraph] = []
    section = ""
    current_top: str | None = None

    with pymupdf.open(path) as document:  # type: ignore[no-untyped-call]
        page_heights = {
            page_number: float(page.rect.height)
            for page_number, page in enumerate(document, start=1)
        }

    for page_number, y0, _y1, relative_size, text in _extract_lines(path):
        if HEADER_RE.match(text) or DOCUMENT_TITLE_RE.match(text):
            continue

        section_match = SECTION_RE.match(text)
        if section_match:
            section = f"{section_match.group(1)}"
            paragraphs.append(
                ParsedParagraph(
                    para_ref=section,
                    parent_ref=None,
                    section=section,
                    kind="heading",
                    text=text,
                    page=page_number,
                )
            )
            continue

        top_match = TOP_PARAGRAPH_RE.match(text)
        if top_match:
            para_ref = top_match.group(1)
            current_top = para_ref
            paragraph_text = TOP_PARAGRAPH_RE.sub("", text, count=1).strip()
            paragraphs.append(
                ParsedParagraph(
                    para_ref=para_ref,
                    parent_ref=None,
                    section=section,
                    kind="paragraph",
                    text=paragraph_text,
                    page=page_number,
                )
            )
            continue

        subitem_match = SUBITEM_RE.match(text)
        if subitem_match and current_top:
            letter = subitem_match.group(1)
            paragraph_text = SUBITEM_RE.sub("", text, count=1).strip()
            paragraphs.append(
                ParsedParagraph(
                    para_ref=f"{current_top}({letter})",
                    parent_ref=current_top,
                    section=section,
                    kind="subitem",
                    text=paragraph_text,
                    page=page_number,
                )
            )
            continue

        page_height = page_heights[page_number]
        footnote_marker = FOOTNOTE_RE.match(text)
        if footnote_marker and y0 > page_height * 0.72 and relative_size < 0.9:
            footnote_number = footnote_marker.group(1)
            paragraph_text = FOOTNOTE_RE.sub("", text, count=1).strip()
            paragraphs.append(
                ParsedParagraph(
                    para_ref=f"fn:{footnote_number}",
                    parent_ref=current_top,
                    section=section,
                    kind="footnote",
                    text=paragraph_text,
                    page=page_number,
                )
            )

    return paragraphs
