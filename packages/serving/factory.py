"""Factory for provider-specific serving backends."""

from __future__ import annotations

from dataclasses import dataclass

from .anthropic_backend import AnthropicBackend
from .base import BaseBackend
from .catalog import ModelSpec
from .echo_backend import EchoBackend
from .exceptions import BackendConfigurationError, BackendProviderError
from .ollama_backend import OllamaBackend
from .openai_backend import OpenAIBackend


@dataclass(frozen=True)
class ProviderSettings:
    """Credentials and trusted provider endpoints.

    Parameters
    ----------
    openai_api_key : str or None
        OpenAI API credential.
    anthropic_api_key : str or None
        Anthropic API credential.
    ollama_base_url : str
        Trusted local Ollama URL.
    compatible_base_url : str or None
        Trusted OpenAI-compatible endpoint.
    compatible_api_key : str or None
        Credential for the compatible endpoint.
    request_timeout_s : float
        Provider request timeout.
    """

    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    ollama_base_url: str = "http://ollama:11434"
    compatible_base_url: str | None = None
    compatible_api_key: str | None = None
    request_timeout_s: float = 120.0


class BackendFactory:
    """Construct and reuse backends without exposing credentials to callers."""

    def __init__(self, settings: ProviderSettings) -> None:
        self._settings = settings
        self._backends: dict[str, BaseBackend] = {}

    def get(self, provider: str) -> BaseBackend:
        """Return the configured backend for a provider.

        Parameters
        ----------
        provider : str
            Stable provider identifier.

        Returns
        -------
        BaseBackend
            Reusable backend instance.

        Raises
        ------
        BackendConfigurationError
            If the provider lacks required server-side configuration.
        """
        normalized = provider.lower()
        existing = self._backends.get(normalized)
        if existing is not None:
            return existing

        backend = self._build(normalized)
        self._backends[normalized] = backend
        return backend

    async def availability(self, selection: ModelSpec) -> tuple[bool, str | None]:
        """Return whether an allowlisted model can currently serve requests."""
        try:
            backend = self.get(selection.provider)
        except BackendConfigurationError as exc:
            return False, str(exc)

        if isinstance(backend, OllamaBackend):
            try:
                models = await backend.list_models()
            except BackendProviderError as exc:
                return False, str(exc)
            if selection.model not in models:
                return False, f"Run make qwen-pull to install {selection.model}"
        return True, None

    async def aclose(self) -> None:
        """Close all constructed provider clients."""
        for backend in self._backends.values():
            await backend.aclose()
        self._backends.clear()

    def _build(self, provider: str) -> BaseBackend:
        if provider == "echo":
            return EchoBackend()
        if provider == "openai":
            if not self._settings.openai_api_key:
                raise BackendConfigurationError(
                    "OpenAI is not configured on this deployment"
                )
            return OpenAIBackend(
                api_key=self._settings.openai_api_key,
                timeout_s=self._settings.request_timeout_s,
            )
        if provider == "anthropic":
            if not self._settings.anthropic_api_key:
                raise BackendConfigurationError(
                    "Anthropic is not configured on this deployment"
                )
            return AnthropicBackend(api_key=self._settings.anthropic_api_key)
        if provider == "ollama":
            return OllamaBackend(
                base_url=self._settings.ollama_base_url,
                timeout_s=self._settings.request_timeout_s,
            )
        if provider == "openai_compatible":
            if (
                not self._settings.compatible_base_url
                or not self._settings.compatible_api_key
            ):
                raise BackendConfigurationError(
                    "The OpenAI-compatible endpoint is not configured on this deployment"
                )
            return OpenAIBackend(
                api_key=self._settings.compatible_api_key,
                base_url=self._settings.compatible_base_url,
                timeout_s=self._settings.request_timeout_s,
            )
        raise BackendConfigurationError(f"Unsupported LLM provider: {provider!r}")
