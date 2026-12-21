from __future__ import annotations

import re

REFERENCE_RE = re.compile(r"\b\d{1,2}\.\d{1,2}(?:\([a-z]\))?")

TOPIC_REFERENCE_TERMS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("governance accountability", "board oversight", "board of directors"), "4.12"),
    (("independent risk management", "independent risk"), "4.9"),
    (("risk controls", "ai risk controls"), "5.1"),
    (("model development lifecycle", "development lifecycle"), "5.7"),
    (("testing and validation", "testing validation"), "5.10"),
    (("monitoring deployed models", "model monitoring"), "5.16"),
    (("human oversight", "human review"), "5.18"),
    (("agent guardrails", "agent safeguards"), "fn:25"),
    (("third-party ai", "third party ai", "vendor obligations"), "fn:23"),
    (("customer-facing ai", "customer facing ai", "prompt injection"), "5.19"),
    (("change management", "ai change"), "5.24"),
    (("reassessment", "material change"), "5.25"),
    (("high-risk ai", "high risk ai"), "5.3"),
    (("inventory of ai", "ai inventory"), "5.20"),
    (("decommissioning", "retire ai"), "5.21"),
    (("vendor risk", "outsourcing risk"), "5.17"),
    (("cybersecurity", "cyber security"), "5.22"),
    (("audit and assurance", "audit assurance"), "4.13"),
)


def extract_references(query: str) -> list[str]:
    return list(dict.fromkeys(match.group(0) for match in REFERENCE_RE.finditer(query)))


def extract_topic_references(query: str) -> list[str]:
    normalized = " ".join(query.lower().split())
    references: list[str] = []
    for terms, reference in TOPIC_REFERENCE_TERMS:
        if any(term in normalized for term in terms) and reference not in references:
            references.append(reference)
    return references
