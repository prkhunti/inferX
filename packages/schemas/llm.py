"""API schemas for model discovery and selection."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class LLMSelection(BaseModel):
    """A provider and model selected for inference."""

    provider: str
    model: str


class ModelProfileResponse(LLMSelection):
    """An allowlisted model enriched with benchmark metadata."""

    model_config = ConfigDict(protected_namespaces=())

    id: str
    name: str
    label: str
    configured: bool
    default: bool
    local: bool
    detail: str | None
    parameter_size: str
    backend_type: str
    max_context_tokens: int
    max_output_tokens: int
    quantization: str | None
    cost_per_1k_input_tokens: float
    cost_per_1k_output_tokens: float
    cost_per_1k_output_effective: float
    tags: list[str]
    notes: str


class ModelCatalogResponse(BaseModel):
    """Model choices exposed by the current deployment."""

    default: LLMSelection
    models: list[ModelProfileResponse]
