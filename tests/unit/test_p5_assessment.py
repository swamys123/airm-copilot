from __future__ import annotations

from airm.domain.routing import identify_ai, route_assessment


def test_fixed_rule_rpa_is_not_ai() -> None:
    is_ai, confidence, _rationale, _third_party = identify_ai(
        {
            "name": "Fixed-rule RPA",
            "business_purpose": "Process invoices with fixed robot rules",
            "system_type": "rpa",
        }
    )
    assert is_ai == "no"
    assert confidence >= 0.9


def test_third_party_embedded_ai_is_identified() -> None:
    is_ai, _confidence, _rationale, third_party = identify_ai(
        {
            "name": "CRM SaaS",
            "business_purpose": "CRM with AI summarisation",
            "system_type": "genai",
            "third_party_providers": ["VendorA"],
        }
    )
    assert is_ai == "yes"
    assert third_party is True


def test_basic_examples_and_full_unknown_route() -> None:
    assert (
        route_assessment(
            {
                "name": "Meeting summariser",
                "business_purpose": "Summarise internal meetings",
                "system_type": "genai",
                "human_involvement": "A human reviews outputs before use",
            }
        )[0]
        == "basic"
    )
    assert (
        route_assessment(
            {
                "name": "Credit scoring",
                "business_purpose": "Underwriting decision",
                "system_type": "ml",
                "customer_facing": True,
            }
        )[0]
        == "full"
    )
