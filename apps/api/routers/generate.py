from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from apps.api.dependencies import (
    get_backend_factory,
    get_model_catalog,
    get_tracker,
)
from apps.api.metrics import (
    INFERENCE_REQUESTS,
    OUTPUT_TOKENS_HISTOGRAM,
    TOKENS_PER_SEC_HISTOGRAM,
    TOTAL_LATENCY_HISTOGRAM,
)
from packages.metrics.service import RequestRecord, metrics_service
from packages.scheduler.tracker import RequestTracker
from packages.schemas.requests import GenerateRequest
from packages.schemas.responses import GenerateResponse, UsageStats
from packages.serving import (
    BackendConfigurationError,
    BackendFactory,
    BackendProviderError,
    ModelCatalog,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", response_model=GenerateResponse, summary="Run a synchronous generation")
async def generate(
    req: GenerateRequest,
    factory: BackendFactory = Depends(get_backend_factory),
    catalog: ModelCatalog = Depends(get_model_catalog),
    tracker: RequestTracker = Depends(get_tracker),
) -> GenerateResponse:
    """Generate a response through the user's allowlisted provider and model."""
    try:
        selection = catalog.resolve(req.provider, req.model)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        backend = factory.get(selection.provider)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    lifecycle = tracker.start_request()
    metric_model = selection.id

    logger.info(
        "generate.start",
        extra={
            "request_id": lifecycle.request_id,
            "provider": selection.provider,
            "model": selection.model,
            "prompt_len": len(req.prompt),
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
        },
    )

    try:
        result = await backend.generate(
            prompt=req.prompt,
            model=selection.model,
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        )
    except BackendProviderError as exc:
        _record_error(req, lifecycle.request_id, selection.provider, selection.model, str(exc))
        INFERENCE_REQUESTS.labels(
            endpoint="generate",
            model=metric_model,
            status="error",
        ).inc()
        logger.exception(
            "generate.error",
            extra={
                "request_id": lifecycle.request_id,
                "provider": selection.provider,
                "model": selection.model,
            },
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        _record_error(
            req,
            lifecycle.request_id,
            selection.provider,
            selection.model,
            "Unexpected provider failure",
        )
        INFERENCE_REQUESTS.labels(
            endpoint="generate",
            model=metric_model,
            status="error",
        ).inc()
        logger.exception(
            "generate.error",
            extra={
                "request_id": lifecycle.request_id,
                "provider": selection.provider,
                "model": selection.model,
            },
        )
        raise HTTPException(status_code=502, detail="Inference provider failed") from exc

    lifecycle.mark_first_token()
    lifecycle.mark_complete()

    latency = lifecycle.to_latency_stats(result.completion_tokens)
    usage = UsageStats(
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.prompt_tokens + result.completion_tokens,
    )

    INFERENCE_REQUESTS.labels(
        endpoint="generate",
        model=metric_model,
        status="success",
    ).inc()
    TOTAL_LATENCY_HISTOGRAM.labels(model=metric_model, endpoint="generate").observe(
        latency.total_latency_ms
    )
    TOKENS_PER_SEC_HISTOGRAM.labels(model=metric_model).observe(latency.tokens_per_sec)
    OUTPUT_TOKENS_HISTOGRAM.labels(model=metric_model).observe(result.completion_tokens)

    metrics_service.record(
        RequestRecord(
            request_id=lifecycle.request_id,
            request_type="generate",
            provider=selection.provider,
            model=selection.model,
            requested_output_tokens=req.max_tokens,
            status="success",
            usage=usage,
            latency=latency,
        )
    )

    logger.info(
        "generate.done",
        extra={
            "request_id": lifecycle.request_id,
            "provider": selection.provider,
            "model": selection.model,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "queue_ms": latency.queue_ms,
            "ttft_ms": latency.ttft_ms,
            "total_latency_ms": latency.total_latency_ms,
            "tokens_per_sec": latency.tokens_per_sec,
        },
    )

    return GenerateResponse(
        request_id=lifecycle.request_id,
        provider=selection.provider,
        model=selection.model,
        text=result.text,
        usage=usage,
        latency=latency,
    )


def _record_error(
    req: GenerateRequest,
    request_id: str,
    provider: str,
    model: str,
    message: str,
) -> None:
    metrics_service.record(
        RequestRecord(
            request_id=request_id,
            request_type="generate",
            provider=provider,
            model=model,
            requested_output_tokens=req.max_tokens,
            status="error",
            error_message=message,
        )
    )
