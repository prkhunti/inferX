"""Discover the model choices enabled by this InferX deployment."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from apps.api.dependencies import get_backend_factory, get_model_catalog
from packages.schemas.llm import (
    LLMSelection,
    ModelCatalogResponse,
    ModelProfileResponse,
)
from packages.schemas.model_profile import ModelProfile, model_registry
from packages.serving import (
    BackendConfigurationError,
    BackendFactory,
    ModelCatalog,
    ModelSpec,
)

router = APIRouter()


@router.get(
    "",
    response_model=ModelCatalogResponse,
    summary="List the allowlisted models and their availability",
)
async def list_models(
    catalog: ModelCatalog = Depends(get_model_catalog),
    factory: BackendFactory = Depends(get_backend_factory),
) -> ModelCatalogResponse:
    """Return safe model metadata for API and dashboard selectors."""
    models = [
        await _to_response(
            selection,
            catalog=catalog,
            factory=factory,
        )
        for selection in catalog.models
    ]
    return ModelCatalogResponse(
        default=LLMSelection(
            provider=catalog.default.provider,
            model=catalog.default.model,
        ),
        models=models,
    )


@router.get(
    "/{provider}/{model:path}",
    response_model=ModelProfileResponse,
    summary="Get one allowlisted model profile",
)
async def get_model(
    provider: str,
    model: str,
    catalog: ModelCatalog = Depends(get_model_catalog),
    factory: BackendFactory = Depends(get_backend_factory),
) -> ModelProfileResponse:
    """Return one model profile by provider and model ID."""
    try:
        selection = catalog.resolve(provider, model)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await _to_response(selection, catalog=catalog, factory=factory)


async def _to_response(
    selection: ModelSpec,
    *,
    catalog: ModelCatalog,
    factory: BackendFactory,
) -> ModelProfileResponse:
    profile = model_registry.find(selection.provider, selection.model)
    configured, detail = await factory.availability(selection)
    metadata = profile or _fallback_profile(selection)
    return ModelProfileResponse(
        id=selection.id,
        name=metadata.name,
        label=selection.label,
        provider=selection.provider,
        model=selection.model,
        configured=configured,
        default=selection.id == catalog.default.id,
        local=selection.local,
        detail=detail,
        parameter_size=metadata.parameter_size,
        backend_type=metadata.backend_type,
        max_context_tokens=metadata.max_context_tokens,
        max_output_tokens=metadata.max_output_tokens,
        quantization=metadata.quantization,
        cost_per_1k_input_tokens=metadata.cost_per_1k_input_tokens,
        cost_per_1k_output_tokens=metadata.cost_per_1k_output_tokens,
        cost_per_1k_output_effective=metadata.estimate_cost_per_1k_output(),
        tags=metadata.tags,
        notes=metadata.notes,
    )


def _fallback_profile(selection: ModelSpec) -> ModelProfile:
    return ModelProfile(
        name=selection.model,
        provider=selection.provider,
        model_id=selection.model,
        backend_type=selection.provider,
        tags=["unprofiled"],
        notes="No benchmark metadata profile is registered for this model.",
    )
