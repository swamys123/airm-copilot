from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["dev", "test", "ci", "prod"] = Field(
        default="dev",
        validation_alias="ENV",
    )
    database_url: str = "postgresql+asyncpg://airm:airm@localhost:5432/airm"
    checkpoint_db_url: str = "postgresql://airm:airm@localhost:5432/airm"
    jwt_secret: SecretStr = SecretStr("")
    llm_provider: Literal["fake", "openrouter"] = "fake"
    embedding_provider: Literal["fake", "gemini"] = "fake"
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    gemini_embedding_model: str = ""
    embedding_dim: int = Field(default=768, gt=0)
    ai_kill_switch: bool = False
    confidence_threshold: float = Field(default=0.7, ge=0, le=1)
    basic_path_review_sample_rate: float = Field(default=0.2, ge=0, le=1)
    otel_exporter_otlp_endpoint: str = ""
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    input_cost_per_million_usd: float = Field(default=0.0, ge=0)
    output_cost_per_million_usd: float = Field(default=0.0, ge=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
