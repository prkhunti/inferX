"""Unit tests for provider-neutral model selection and backend construction."""

from __future__ import annotations

import pytest

from packages.serving import (
    BackendConfigurationError,
    BackendFactory,
    EchoBackend,
    ModelCatalog,
    ModelSpec,
    ProviderSettings,
    parse_model_specs,
)


def test_parse_model_specs_preserves_order_and_deduplicates() -> None:
    specs = parse_model_specs(
        "ollama::qwen2.5:1.5b-instruct,openai::gpt-4o-mini,"
        "ollama::qwen2.5:1.5b-instruct"
    )
    assert [spec.id for spec in specs] == [
        "ollama::qwen2.5:1.5b-instruct",
        "openai::gpt-4o-mini",
    ]


def test_parse_model_specs_rejects_unknown_provider() -> None:
    with pytest.raises(BackendConfigurationError, match="Unsupported LLM provider"):
        parse_model_specs("untrusted::some-model")


def test_catalog_resolves_default_and_explicit_selection() -> None:
    models = parse_model_specs("echo::echo,openai::gpt-4o-mini")
    catalog = ModelCatalog(models, default=ModelSpec("echo", "echo"))

    assert catalog.resolve(None, None).id == "echo::echo"
    assert catalog.resolve("openai", "gpt-4o-mini").id == "openai::gpt-4o-mini"
    assert catalog.resolve(None, "gpt-4o-mini").id == "openai::gpt-4o-mini"


def test_catalog_rejects_non_allowlisted_model() -> None:
    catalog = ModelCatalog(
        parse_model_specs("echo::echo"),
        default=ModelSpec("echo", "echo"),
    )
    with pytest.raises(BackendConfigurationError, match="not enabled"):
        catalog.resolve("openai", "gpt-4o")


def test_factory_builds_free_echo_backend_without_credentials() -> None:
    factory = BackendFactory(ProviderSettings())
    assert isinstance(factory.get("echo"), EchoBackend)


def test_factory_rejects_unconfigured_hosted_provider() -> None:
    factory = BackendFactory(ProviderSettings())
    with pytest.raises(BackendConfigurationError, match="OpenAI is not configured"):
        factory.get("openai")
