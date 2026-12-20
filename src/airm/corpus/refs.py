from __future__ import annotations

import re

REFERENCE_RE = re.compile(r"\b\d{1,2}\.\d{1,2}(?:\([a-z]\))?")


def extract_references(query: str) -> list[str]:
    return list(dict.fromkeys(match.group(0) for match in REFERENCE_RE.finditer(query)))
