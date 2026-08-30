"""Allowlisted provider and model catalog for per-request selection."""

from __future__ import annotations

from dataclasses import dataclass

from .exceptions import BackendConfigurationError

SUPPORTED_PROVIDERS = frozenset(
    {"anthropic", "echo", "ollama", "openai", "openai_compatible"}
)


@dataclass(frozen=True)
class ModelSpec:
    """A server-approved provider and model pair.

    Parameters
    ----------
    provider : str
        Stable provider identifier.
    model : str
        Provider-specific model identifier.
    """

    provider: str
    model: str

    @property
    def id(self) -> str:
        """Return the canonical ``provider::model`` identifier."""
        return f"{self.provider}::{self.model}"

    @property
    def label(self) -> str:
        """Return a readable label for user interfaces."""
        provider_label = {
            "anthropic": "Anthropic",
            "echo": "Offline test",
            "ollama": "Local",
            "openai": "OpenAI",
            "openai_compatible": "Compatible API",
        }.get(self.provider, self.provider.replace("_", " ").title())
        return f"{provider_label} · {self.model}"

    @property
    def local(self) -> bool:
        """Return whether the model runs without a paid remote API."""
        return self.provider in {"echo", "ollama"}


def parse_model_specs(value: str) -> tuple[ModelSpec, ...]:
    """Parse a comma-separated ``provider::model`` allowlist.

    Parameters
    ----------
    value : str
        Comma-separated provider and model entries.

    Returns
    -------
    tuple[ModelSpec, ...]
        Deduplicated entries in declaration order.

    Raises
    ------
    BackendConfigurationError
        If an entry is malformed or uses an unsupported provider.
    """
    specs: list[ModelSpec] = []
    seen: set[str] = set()
    for raw_entry in value.split(","):
        entry = raw_entry.strip()
        if not entry:
            continue
        provider, separator, model = entry.partition("::")
        provider = provider.strip().lower()
        model = model.strip()
        if not separator or not provider or not model:
            raise BackendConfigurationError(
                f"Invalid LLM model entry {entry!r}; expected provider::model"
            )
        if provider not in SUPPORTED_PROVIDERS:
            supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
            raise BackendConfigurationError(
                f"Unsupported LLM provider {provider!r}; choose one of: {supported}"
            )
        spec = ModelSpec(provider=provider, model=model)
        if spec.id not in seen:
            specs.append(spec)
            seen.add(spec.id)

    if not specs:
        raise BackendConfigurationError(
            "LLM_ALLOWED_MODELS must contain at least one provider::model entry"
        )
    return tuple(specs)


class ModelCatalog:
    """Resolve user model choices against a server-controlled allowlist.

    Parameters
    ----------
    models : tuple[ModelSpec, ...]
        Models enabled by the deployment.
    default : ModelSpec
        Selection used when a request omits provider and model.
    """

    def __init__(self, models: tuple[ModelSpec, ...], default: ModelSpec) -> None:
        self._models = models
        self._by_id = {model.id: model for model in models}
        if default.id not in self._by_id:
            raise BackendConfigurationError(
                f"Default model {default.id!r} is not present in LLM_ALLOWED_MODELS"
            )
        self._default = self._by_id[default.id]

    @property
    def models(self) -> tuple[ModelSpec, ...]:
        """Return enabled models in display order."""
        return self._models

    @property
    def default(self) -> ModelSpec:
        """Return the deployment default."""
        return self._default

    def resolve(self, provider: str | None, model: str | None) -> ModelSpec:
        """Resolve an optional request selection.

        A model-only selection is accepted for backward compatibility when it
        identifies exactly one allowlisted entry.

        Parameters
        ----------
        provider : str or None
            Requested provider.
        model : str or None
            Requested provider-specific model.

        Returns
        -------
        ModelSpec
            The resolved allowlisted selection.

        Raises
        ------
        BackendConfigurationError
            If the selection is incomplete, ambiguous, or disabled.
        """
        if provider is None and model is None:
            return self._default
        if provider and model:
            model_id = f"{provider.lower()}::{model}"
            try:
                return self._by_id[model_id]
            except KeyError as exc:
                raise BackendConfigurationError(
                    f"Model {model_id!r} is not enabled by this deployment"
                ) from exc
        if provider:
            raise BackendConfigurationError(
                "A model is required when selecting an LLM provider"
            )

        assert model is not None
        if model in self._by_id:
            return self._by_id[model]
        matches = [spec for spec in self._models if spec.model == model]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise BackendConfigurationError(
                f"Model {model!r} is ambiguous; include the provider"
            )
        raise BackendConfigurationError(
            f"Model {model!r} is not enabled by this deployment"
        )
