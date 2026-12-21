from __future__ import annotations

import re

NRIC_FIN_RE = re.compile(r"\b[STFGM]\d{7}[A-Z]\b", re.IGNORECASE)
SG_PHONE_RE = re.compile(r"(?:\+65[\s-]?)?[3689]\d{3}[\s-]?\d{4}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
LONG_DIGIT_RE = re.compile(r"\b\d{12,}\b")


def redact_pii(text: str) -> str:
    redacted = LONG_DIGIT_RE.sub("[REDACTED_DIGITS]", text)
    redacted = NRIC_FIN_RE.sub("[REDACTED_NRIC]", redacted)
    redacted = SG_PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    return redacted


redact_text = redact_pii
