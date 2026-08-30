from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from packages.serving import (
    ModelCatalog,
    ModelSpec,
    ProviderSettings,
    parse_model_specs,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # -- API -------------------------------------------------------------------
    app_name: str = "InferX"
    debug: bool = False

    # -- LLM providers ---------------------------------------------------------
    llm_provider: str = "echo"
    llm_model: str = "echo"
    llm_allowed_models: str = (
        "ollama::qwen2.5:1.5b-instruct,"
        "openai::gpt-4o-mini,"
        "openai::gpt-4o,"
        "openai::gpt-3.5-turbo,"
        "anthropic::claude-sonnet-4-6,"
        "echo::echo"
    )
    llm_request_timeout_s: float = 120.0
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://ollama:11434"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""

    # -- Database --------------------------------------------------------------
    # Defaults assume Compose service names; this app is not
    # supported outside the Docker Compose stack.
    database_url: str = "postgresql+asyncpg://inferx:inferx@postgres:5432/inferx"

    # -- Redis -----------------------------------------------------------------
    redis_url: str = "redis://redis:6379/0"

    @property
    def model_catalog(self) -> ModelCatalog:
        """Return the server-controlled model allowlist."""
        return ModelCatalog(
            parse_model_specs(self.llm_allowed_models),
            default=ModelSpec(
                provider=self.llm_provider.lower(),
                model=self.llm_model,
            ),
        )

    @property
    def provider_settings(self) -> ProviderSettings:
        """Return credentials and trusted endpoints for backend construction."""
        return ProviderSettings(
            openai_api_key=self.openai_api_key or None,
            anthropic_api_key=self.anthropic_api_key or None,
            ollama_base_url=self.ollama_base_url,
            compatible_base_url=self.openai_compatible_base_url or None,
            compatible_api_key=self.openai_compatible_api_key or None,
            request_timeout_s=self.llm_request_timeout_s,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
