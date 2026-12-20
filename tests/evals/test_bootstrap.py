from airm.core.config import Settings


def test_offline_providers_are_the_default() -> None:
    settings = Settings()

    assert settings.llm_provider == "fake"
    assert settings.embedding_provider == "fake"
