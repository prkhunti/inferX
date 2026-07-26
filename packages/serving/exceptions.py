"""Normalized errors raised by model serving backends."""

from __future__ import annotations


class BackendError(RuntimeError):
    """Base error for provider-neutral serving failures."""


class BackendConfigurationError(BackendError):
    """Raised when a selected provider is not configured."""


class BackendProviderError(BackendError):
    """Raised when a provider cannot complete a request."""
