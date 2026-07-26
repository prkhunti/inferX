from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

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
    TTFT_HISTOGRAM,
)
from packages.metrics.service import RequestRecord, metrics_service
from packages.scheduler.tracker import RequestLifecycle, RequestTracker
from packages.schemas.requests import GenerateRequest
from packages.schemas.responses import UsageStats
from packages.serving import (
    BackendConfigurationError,
    BackendFactory,
    BackendProviderError,
    BaseBackend,
    ModelCatalog,
    ModelSpec,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _sse(data: dict) -> str:
    """Format a dictionary as a Server-Sent Events data line."""
    return f"data: {json.dumps(data)}\n\n"


async def _token_stream(
    req: GenerateRequest,
    selection: ModelSpec,
    backend: BaseBackend,
    lifecycle: RequestLifecycle,
) -> AsyncIterator[str]:
    first_token_seen = False
    prompt_tokens = 0
    completion_tokens = 0
    metric_model = selection.id

    try:
        async for chunk in backend.stream(
            prompt=req.prompt,
            model=selection.model,
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        ):
            if chunk.is_final:
                prompt_tokens = chunk.prompt_tokens or 0
                completion_tokens = chunk.completion_tokens or 0
                break

            if not first_token_seen:
                lifecycle.mark_first_token()
                first_token_seen = True

            yield _sse({"token": chunk.token, "request_id": lifecycle.request_id})

    except BackendProviderError as exc:
        _record_stream_error(req, selection, lifecycle.request_id, str(exc))
        INFERENCE_REQUESTS.labels(
            endpoint="stream",
            model=metric_model,
            status="error",
        ).inc()
        logger.exception(
            "stream.error",
            extra={
                "request_id": lifecycle.request_id,
                "provider": selection.provider,
                "model": selection.model,
            },
        )
        yield _sse({"error": str(exc), "request_id": lifecycle.request_id})
        return
    except Exception:
        _record_stream_error(
            req,
            selection,
            lifecycle.request_id,
            "Unexpected provider failure",
        )
        INFERENCE_REQUESTS.labels(
            endpoint="stream",
            model=metric_model,
            status="error",
        ).inc()
        logger.exception(
            "stream.error",
            extra={
                "request_id": lifecycle.request_id,
                "provider": selection.provider,
                "model": selection.model,
            },
        )
        yield _sse(
            {
                "error": "Inference provider failed",
                "request_id": lifecycle.request_id,
            }
        )
        return

    lifecycle.mark_complete()
    latency = lifecycle.to_latency_stats(completion_tokens)
    usage = UsageStats(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )

    INFERENCE_REQUESTS.labels(
        endpoint="stream",
        model=metric_model,
        status="success",
    ).inc()
    TTFT_HISTOGRAM.labels(model=metric_model).observe(latency.ttft_ms)
    TOTAL_LATENCY_HISTOGRAM.labels(model=metric_model, endpoint="stream").observe(
        latency.total_latency_ms
    )
    TOKENS_PER_SEC_HISTOGRAM.labels(model=metric_model).observe(latency.tokens_per_sec)
    OUTPUT_TOKENS_HISTOGRAM.labels(model=metric_model).observe(completion_tokens)

    metrics_service.record(
        RequestRecord(
            request_id=lifecycle.request_id,
            request_type="stream",
            provider=selection.provider,
            model=selection.model,
            requested_output_tokens=req.max_tokens,
            status="success",
            usage=usage,
            latency=latency,
        )
    )

    logger.info(
        "stream.done",
        extra={
            "request_id": lifecycle.request_id,
            "provider": selection.provider,
            "model": selection.model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "ttft_ms": latency.ttft_ms,
            "total_latency_ms": latency.total_latency_ms,
            "tokens_per_sec": latency.tokens_per_sec,
        },
    )

    yield _sse(
        {
            "done": True,
            "request_id": lifecycle.request_id,
            "provider": selection.provider,
            "model": selection.model,
            "usage": usage.model_dump(),
            "latency": latency.model_dump(),
        }
    )
    yield "data: [DONE]\n\n"


@router.post(
    "",
    summary="Stream tokens via Server-Sent Events",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "SSE token stream",
        },
        422: {"description": "Model selection is not allowlisted"},
        502: {"description": "Provider error emitted as an SSE event"},
    },
)
async def stream(
    req: GenerateRequest,
    factory: BackendFactory = Depends(get_backend_factory),
    catalog: ModelCatalog = Depends(get_model_catalog),
    tracker: RequestTracker = Depends(get_tracker),
) -> StreamingResponse:
    """Stream a response through the user's allowlisted provider and model."""
    try:
        selection = catalog.resolve(req.provider, req.model)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        backend = factory.get(selection.provider)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    lifecycle = tracker.start_request()
    logger.info(
        "stream.start",
        extra={
            "request_id": lifecycle.request_id,
            "provider": selection.provider,
            "model": selection.model,
            "prompt_len": len(req.prompt),
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
        },
    )

    return StreamingResponse(
        _token_stream(req, selection, backend, lifecycle),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Request-Id": lifecycle.request_id,
        },
    )


def _record_stream_error(
    req: GenerateRequest,
    selection: ModelSpec,
    request_id: str,
    message: str,
) -> None:
    metrics_service.record(
        RequestRecord(
            request_id=request_id,
            request_type="stream",
            provider=selection.provider,
            model=selection.model,
            requested_output_tokens=req.max_tokens,
            status="error",
            error_message=message,
        )
    )
