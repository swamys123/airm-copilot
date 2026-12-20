from __future__ import annotations

from dataclasses import dataclass

from airm.corpus.parser import ParsedParagraph


@dataclass(frozen=True)
class CorpusChunk:
    para_ref: str
    parent_ref: str | None
    section: str
    kind: str
    text: str
    full_text: str
    page: int
    embedding: list[float] | None = None


def chunk_paragraphs(paragraphs: list[ParsedParagraph]) -> list[CorpusChunk]:
    children_by_parent: dict[str, list[ParsedParagraph]] = {}
    for paragraph in paragraphs:
        if paragraph.parent_ref:
            children_by_parent.setdefault(paragraph.parent_ref, []).append(paragraph)

    chunks: list[CorpusChunk] = []
    for paragraph in paragraphs:
        full_text = paragraph.text
        if paragraph.kind == "paragraph":
            child_text = [
                child.text
                for child in children_by_parent.get(paragraph.para_ref, [])
                if child.kind == "subitem"
            ]
            if child_text:
                full_text = f"{paragraph.text}\n" + "\n".join(child_text)

        chunks.append(
            CorpusChunk(
                para_ref=paragraph.para_ref,
                parent_ref=paragraph.parent_ref,
                section=paragraph.section,
                kind=paragraph.kind,
                text=paragraph.text,
                full_text=full_text,
                page=paragraph.page,
            )
        )
    return chunks
