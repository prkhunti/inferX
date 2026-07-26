from __future__ import annotations

import logging

from apps.api.config import get_settings
from packages.scheduler.tracker import RequestTracker
from packages.serving import BackendFactory, ModelCatalog

logger = logging.getLogger(__name__)

_settings = get_settings()
_catalog = _settings.model_catalog
_backend_factory = BackendFactory(_settings.provider_settings)


def get_backend_factory() -> BackendFactory:
    """Return the process-wide provider backend factory."""
    return _backend_factory


def get_model_catalog() -> ModelCatalog:
    """Return the process-wide allowlisted model catalog."""
    return _catalog


def get_tracker() -> RequestTracker:
    return RequestTracker()
