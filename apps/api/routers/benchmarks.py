from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from apps.api.dependencies import get_backend_factory, get_model_catalog
from apps.api.store import benchmark_store
from packages.benchmarks.runner import BenchmarkRun, run_suite
from packages.benchmarks.suite import BenchmarkSuiteConfig
from packages.serving import (
    BackendConfigurationError,
    BackendFactory,
    ModelCatalog,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_SUITES_DIR = Path("configs/benchmark_suites")


class RunRequest(BaseModel):
    """Inline suite definition or an allowlisted benchmark suite filename."""

    suite: BenchmarkSuiteConfig | None = Field(
        default=None,
        description="Inline suite definition",
    )
    suite_file: str | None = Field(
        default=None,
        description="Filename inside configs/benchmark_suites/",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "suite": {
                    "name": "quick_smoke",
                    "provider": "ollama",
                    "model": "qwen2.5:1.5b-instruct",
                    "concurrency_levels": [1, 5],
                    "prompt_lengths": [100],
                    "output_lengths": [100],
                    "streaming": [False],
                    "runs_per_case": 3,
                }
            }
        }
    }


class RunSummary(BaseModel):
    id: str
    suite_name: str
    provider: str
    model: str
    status: str
    started_at: str | None
    completed_at: str | None
    total_cases: int
    error: str | None


class CaseStatsResponse(BaseModel):
    case_name: str
    provider: str
    model: str
    concurrency: int
    prompt_length: int
    output_length: int
    streaming: bool
    total_requests: int
    successful_requests: int
    error_rate: float
    min_latency_ms: float
    p25_latency_ms: float
    p50_latency_ms: float
    p75_latency_ms: float
    p90_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    max_latency_ms: float
    avg_latency_ms: float
    avg_ttft_ms: float
    p50_ttft_ms: float
    p95_ttft_ms: float
    p99_ttft_ms: float
    throughput_rps: float
    throughput_tps: float
    wall_time_sec: float
    avg_cost_per_request: float
    total_cost: float
    cost_per_1k_output_tokens: float


class RunResultsResponse(BaseModel):
    id: str
    suite_name: str
    provider: str
    model: str
    status: str
    started_at: str | None
    completed_at: str | None
    cases: list[CaseStatsResponse]


class CompareRunEntry(BaseModel):
    """One run and its cases in a comparison response."""

    id: str
    suite_name: str
    provider: str
    model: str
    started_at: str | None
    cases: list[CaseStatsResponse]


class CompareResponse(BaseModel):
    runs: list[CompareRunEntry]


def _to_summary(run: BenchmarkRun) -> RunSummary:
    return RunSummary(
        id=run.id,
        suite_name=run.suite_name,
        provider=run.provider,
        model=run.model,
        status=run.status,
        started_at=run.started_at.isoformat() if run.started_at else None,
        completed_at=run.completed_at.isoformat() if run.completed_at else None,
        total_cases=run.total_cases(),
        error=run.error,
    )


def _to_results(run: BenchmarkRun) -> RunResultsResponse:
    return RunResultsResponse(
        id=run.id,
        suite_name=run.suite_name,
        provider=run.provider,
        model=run.model,
        status=run.status,
        started_at=run.started_at.isoformat() if run.started_at else None,
        completed_at=run.completed_at.isoformat() if run.completed_at else None,
        cases=[CaseStatsResponse(**case.__dict__) for case in run.case_stats],
    )


def _load_suite(req: RunRequest) -> BenchmarkSuiteConfig:
    if req.suite:
        return req.suite
    if req.suite_file:
        filename = Path(req.suite_file)
        if filename.name != req.suite_file or filename.suffix not in {".yaml", ".yml"}:
            raise HTTPException(status_code=422, detail="Invalid benchmark suite filename")
        path = _SUITES_DIR / filename
        try:
            return BenchmarkSuiteConfig.from_yaml(path)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail=f"Suite file not found: {filename}",
            ) from exc
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid suite file: {exc}") from exc
    raise HTTPException(
        status_code=422,
        detail="Provide either 'suite' (inline) or 'suite_file' (YAML filename).",
    )


@router.post(
    "/run",
    response_model=RunSummary,
    status_code=202,
    summary="Start a benchmark run",
)
async def start_run(
    req: RunRequest,
    background_tasks: BackgroundTasks,
    factory: BackendFactory = Depends(get_backend_factory),
    catalog: ModelCatalog = Depends(get_model_catalog),
) -> RunSummary:
    """Launch a benchmark using an allowlisted provider and model."""
    cfg = _load_suite(req)
    try:
        selection = catalog.resolve(cfg.provider, cfg.model)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        backend = factory.get(selection.provider)
    except BackendConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    resolved_cfg = cfg.model_copy(
        update={
            "provider": selection.provider,
            "model": selection.model,
        }
    )
    run = BenchmarkRun(
        suite_name=cfg.name,
        provider=selection.provider,
        model=selection.model,
        status="pending",
    )
    benchmark_store.save(run)

    logger.info(
        "benchmark.run_accepted",
        extra={
            "run_id": run.id,
            "suite": cfg.name,
            "provider": selection.provider,
            "model": selection.model,
        },
    )

    background_tasks.add_task(run_suite, resolved_cfg, backend, run)
    return _to_summary(run)


@router.get("", response_model=list[RunSummary], summary="List all benchmark runs")
async def list_runs() -> list[RunSummary]:
    return [_to_summary(run) for run in benchmark_store.list_all()]


@router.get(
    "/compare",
    response_model=CompareResponse,
    summary="Compare multiple completed runs",
)
async def compare_runs(ids: str) -> CompareResponse:
    """Fetch completed runs for side-by-side comparison."""
    run_ids = [run_id.strip() for run_id in ids.split(",") if run_id.strip()]
    if len(run_ids) < 2:
        raise HTTPException(status_code=422, detail="Provide at least two run IDs.")

    entries: list[CompareRunEntry] = []
    for run_id in run_ids:
        run = benchmark_store.get(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
        if run.status != "completed":
            logger.warning(
                "benchmark.compare_skip",
                extra={"run_id": run_id, "status": run.status},
            )
            continue

        entries.append(
            CompareRunEntry(
                id=run.id,
                suite_name=run.suite_name,
                provider=run.provider,
                model=run.model,
                started_at=run.started_at.isoformat() if run.started_at else None,
                cases=[CaseStatsResponse(**case.__dict__) for case in run.case_stats],
            )
        )

    if not entries:
        raise HTTPException(
            status_code=422,
            detail="No completed runs found among provided IDs.",
        )
    return CompareResponse(runs=entries)


@router.get("/{run_id}", response_model=RunSummary, summary="Get run status")
async def get_run(run_id: str) -> RunSummary:
    run = benchmark_store.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
    return _to_summary(run)


@router.get(
    "/{run_id}/results",
    response_model=RunResultsResponse,
    summary="Get full results",
)
async def get_results(run_id: str) -> RunResultsResponse:
    run = benchmark_store.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found")
    if run.status == "pending":
        raise HTTPException(status_code=202, detail="Run has not started yet")
    if run.status == "running":
        raise HTTPException(status_code=202, detail="Run is still in progress")
    return _to_results(run)
