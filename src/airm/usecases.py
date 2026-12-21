from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SystemType(StrEnum):
    ML = "ml"
    GENAI = "genai"
    AGENT = "agent"
    RULES = "rules"
    RPA = "rpa"
    UNKNOWN = "unknown"


class UseCaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    business_purpose: str = Field(min_length=1)
    business_unit: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    jurisdictions: list[str] = Field(default_factory=list)
    system_type: SystemType
    data_used: str = Field(min_length=1)
    data_classification: Literal["public", "internal", "confidential", "restricted"]
    dependencies: list[str] = Field(default_factory=list)
    third_party_providers: list[str] = Field(default_factory=list)
    customer_facing: bool = False
    level_of_autonomy: Literal["none", "assistive", "semi_autonomous", "autonomous"]
    human_involvement: str = Field(min_length=1)
    intended_deployment_date: date | None = None
    lifecycle_status: Literal["draft", "active", "decommissioned"] = "draft"
    agent_identifier: str | None = None
    agent_tools: list[str] = Field(default_factory=list)
    agent_components: list[str] = Field(default_factory=list)
    agent_guardrails: list[str] = Field(default_factory=list)
    third_party_provider_identifier: str | None = None

    @model_validator(mode="after")
    def validate_agent_and_third_party(self) -> UseCaseCreate:
        if self.system_type == SystemType.AGENT:
            if not self.agent_identifier or not self.agent_tools or not self.agent_guardrails:
                raise ValueError(
                    "Agent use cases require agent_identifier, agent_tools, and agent_guardrails"
                )
        if self.third_party_providers and not self.third_party_provider_identifier:
            raise ValueError("Third-party use cases require third_party_provider_identifier")
        return self
