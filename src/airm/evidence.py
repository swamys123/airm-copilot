from __future__ import annotations

from pathlib import Path

MAX_EVIDENCE_BYTES = 20 * 1024 * 1024
ALLOWED_EVIDENCE_TYPES = {
    "application/pdf": ".pdf",
    "text/markdown": ".md",
    "text/plain": ".txt",
}


def validate_evidence(
    *,
    filename: str,
    content_type: str,
    size_bytes: int,
) -> str:
    if content_type not in ALLOWED_EVIDENCE_TYPES:
        raise ValueError("Unsupported evidence type")
    suffix = Path(filename).suffix.lower()
    if suffix not in set(ALLOWED_EVIDENCE_TYPES.values()):
        raise ValueError("Unsupported evidence filename")
    if size_bytes <= 0:
        raise ValueError("Evidence file is empty")
    if size_bytes > MAX_EVIDENCE_BYTES:
        raise ValueError("Evidence exceeds 20 MB limit")
    return suffix
