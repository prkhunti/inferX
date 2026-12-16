# InferX

Provider-neutral LLM inference benchmarking with a real, no-API-key local test path.

[![CI](https://github.com/prkhunti/inferX/actions/workflows/ci.yml/badge.svg)](https://github.com/prkhunti/inferX/actions/workflows/ci.yml)
[![Local Qwen benchmark](https://github.com/prkhunti/inferX/actions/workflows/qwen.yaml/badge.svg)](https://github.com/prkhunti/inferX/actions/workflows/qwen.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](infra/docker-compose.yaml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

InferX is a portfolio/reference implementation of an LLM inference and benchmarking
platform. It compares latency, time to first token, throughput, streaming behavior,
error rates, and estimated cost across allowlisted model-serving configurations.

Users choose their preferred provider and model in the dashboard or API. OpenAI,
Anthropic, local Ollama, and one trusted OpenAI-compatible endpoint share the same
serving contract. The repository also includes:

- `qwen2.5:1.5b-instruct` through Ollama for a real, local, full-application test
  without a paid API key
- an offline echo backend for deterministic development and zero-secret CI

> InferX is published as a portfolio and reference implementation. It is not a
> production inference service, and benchmark results should not be treated as
> universal model or provider claims.

## Why InferX

LLM-serving choices are workload-dependent. A configuration with good average
latency may have poor tail latency under concurrency; streaming can improve
perceived responsiveness without improving total completion time; and a cheaper
model can become expensive when prompts or outputs grow.

InferX makes those tradeoffs inspectable:

- run repeatable benchmark suites defined in YAML
- compare synchronous and server-sent-event streaming paths
- select an allowlisted provider and model per request or benchmark
- measure queue time, time to first token, total latency, throughput, and errors
- persist request traces in PostgreSQL and compare benchmark results in memory
- explore results in a Next.js dashboard
- expose application metrics to Prometheus

## Key Features

- **Provider-neutral serving**: one typed backend contract for OpenAI, Anthropic,
  Ollama, OpenAI-compatible APIs, and the offline echo backend.
- **Safe model selection**: users select only server-allowlisted
  `provider::model` pairs; credentials and provider base URLs remain server-side.
- **Real free-model smoke path**: `make qwen-smoke` checks the complete application
  with local Qwen rather than replacing the model with a mock.
- **Benchmark orchestration**: YAML suites expand concurrency, prompt length,
  output length, and streaming cases for a selected provider/model pair.
- **Useful distributions**: P25/P50/P75/P90/P95/P99 latency, TTFT, requests per
  second, tokens per second, error rate, and cost estimates.
- **Operational visibility**: persisted traces, structured logs, health checks,
  and Prometheus metrics.
- **Portfolio-ready stack**: Docker-only setup, Alembic migrations, automated
  tests, Ruff, mypy, dashboard production builds, and GitHub Actions CI.

## Architecture

```mermaid
flowchart LR
    U["Dashboard or API client"] -->|"REST or SSE"| A["FastAPI API"]
    A --> C["Allowlisted model catalog"]
    C --> F["Backend factory"]
    F --> O["OpenAI"]
    F --> N["Anthropic"]
    F --> Q["Ollama / local Qwen"]
    F --> X["Trusted OpenAI-compatible API"]
    F --> E["Offline echo backend"]
    A --> B["Async benchmark runner"]
    A --> D[("PostgreSQL")]
    B --> D
    A --> P["Prometheus metrics"]
```

The browser receives provider/model availability from `GET /models`. It never
receives API keys or arbitrary endpoint configuration. Selection is resolved
through the server-owned catalog before a backend is constructed.

## Supported Providers

| Provider | Example model | Credential | Intended use |
| --- | --- | --- | --- |
| Ollama | `qwen2.5:1.5b-instruct` | None | Real local development and full-app smoke testing |
| OpenAI | `gpt-4o-mini` | `OPENAI_API_KEY` | Hosted OpenAI inference |
| Anthropic | `claude-sonnet-4-6` | `ANTHROPIC_API_KEY` | Hosted Anthropic inference |
| OpenAI-compatible | Server-configured model ID | Optional provider key | One trusted compatible endpoint |
| Echo | `echo` | None | Deterministic offline development and CI |

Model availability is configuration-driven. A model may be visible but marked
unavailable until its provider credential or trusted endpoint is configured.

## Quick Start: Offline Echo

Use Docker Compose v2 with `--wait` support and Make. [Download the ZIP](https://github.com/prkhunti/inferX/archive/refs/heads/main.zip)
and open `inferX-main`, or clone the repository.

```bash
git clone https://github.com/prkhunti/inferX.git
cd inferX
```

From the project root, run the following commands. The example settings work
without a model download or API key. Skip the copy if you already have a `.env`.

```bash
cp .env.example .env
make up-build
make migrate
make smoke
```

Expect `"status": "ok"` and two successful benchmark cases. Open the
[dashboard](http://localhost:3000) or [API docs](http://localhost:8000/docs).
The `echo::echo` backend exercises both generation modes and database writes.
It provides no measure of model quality. Run `make down` when finished.

## Quick Start: Real Local Qwen

To test without installing anything locally, open [Local Qwen benchmark](https://github.com/prkhunti/inferX/actions/workflows/qwen.yaml)
in GitHub Actions and select **Run workflow** on `main`. You need write access
to run it, or you can use your own fork with Actions enabled. The workflow runs
`qwen2.5:1.5b-instruct` through Ollama on the runner with cloud inference
disabled. It uses no hosted API keys. Regular push CI stays offline for inference.

The run checks the selected model on both synchronous and streamed responses,
reads back their traces and metrics, runs two benchmark cases and checks the
dashboard proxy, playground and benchmarks page. Timings depend on the runner.

### Prerequisites

- Docker Desktop or Docker Engine
- Docker Compose v2 (`docker compose`)
- `make`
- enough local disk and memory for the Qwen/Ollama model

InferX runs entirely through Docker Compose; Python and Node do not need to be
installed on the host. Use the checkout and environment file from the offline setup.

```bash
make qwen-up
make qwen-smoke
```

`make qwen-up` starts Ollama, downloads the local Qwen model on first use,
builds the full stack, and applies database migrations. The download is kept in
a named Docker volume for later runs.

Open:

| Service | URL |
| --- | --- |
| Dashboard | <http://localhost:3000> |
| API docs | <http://localhost:8000/docs> |
| API health | <http://localhost:8000/health> |
| Prometheus | <http://localhost:9090> |

The smoke test verifies model discovery, synchronous generation, SSE streaming,
request persistence, request metrics, and both synchronous and streaming
benchmark flows.

Stop the stack while keeping the downloaded model:

```bash
make qwen-down
```

Use `make down-v` only when you also want to delete local database, Redis, and
model volumes.

## Select A Provider And Model

The dashboard reads `GET /models` and sends the chosen provider/model pair with
inference and benchmark requests. The same selection is available through the
API:

```bash
curl -X POST http://localhost:8000/generate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Explain time to first token in one sentence.",
    "provider": "ollama",
    "model": "qwen2.5:1.5b-instruct",
    "max_tokens": 64
  }'
```

For a hosted provider, put the server credential in `.env` and keep the
corresponding pair in `LLM_ALLOWED_MODELS`:

```dotenv
OPENAI_API_KEY=replace-with-your-key
ANTHROPIC_API_KEY=replace-with-your-key
LLM_ALLOWED_MODELS=openai::gpt-4o-mini,anthropic::claude-sonnet-4-6,echo::echo
```

To use one trusted OpenAI-compatible service:

```dotenv
OPENAI_COMPATIBLE_BASE_URL=https://provider.example/v1
OPENAI_COMPATIBLE_API_KEY=replace-with-your-key
LLM_ALLOWED_MODELS=openai_compatible::provider-model,echo::echo
```

Requests cannot submit credentials or arbitrary base URLs.

## Run A Benchmark

From the dashboard, open **Benchmarks**, choose a provider/model and workload
parameters, then start a run.

From the API:

```bash
curl -X POST http://localhost:8000/benchmarks/run \
  -H "Content-Type: application/json" \
  -d '{"suite_file": "qwen_smoke.yaml"}'
```

Use `default.yaml` for the offline echo path.

Poll the returned run ID and compare completed runs:

```bash
curl http://localhost:8000/benchmarks/{run_id}
curl http://localhost:8000/benchmarks/{run_id}/results
curl "http://localhost:8000/benchmarks/compare?ids={run_id_1},{run_id_2}"
```

Prebuilt suites live in `configs/benchmark_suites/`:

| Suite | Focus |
| --- | --- |
| `default.yaml` | Small baseline run |
| `qwen_smoke.yaml` | Fast real-model system verification |
| `concurrency_scaling.yaml` | Tail latency and throughput under concurrency |
| `streaming_vs_sync.yaml` | Streaming versus non-streaming behavior |
| `prompt_length_sensitivity.yaml` | Prompt-length impact |
| `output_length_sensitivity.yaml` | Output-length impact |
| `model_comparison.yaml` | Provider/model comparison |
| `batching_tradeoff.yaml` | Concurrency tradeoffs relevant to batching |

## Environment Variables

Copy `.env.example` to `.env`. Compose injects `DATABASE_URL`, `REDIS_URL`, and
`NEXT_PUBLIC_API_URL` with internal service hostnames; do not override those
values for the supported Docker workflow.

| Variable | Required | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | Yes | Default provider when a request omits a selection |
| `LLM_MODEL` | Yes | Default provider-specific model ID |
| `LLM_ALLOWED_MODELS` | Yes | Comma-separated `provider::model` allowlist |
| `LLM_REQUEST_TIMEOUT_S` | No | Provider request timeout |
| `OPENAI_API_KEY` | For OpenAI | Server-side OpenAI credential |
| `ANTHROPIC_API_KEY` | For Anthropic | Server-side Anthropic credential |
| `OLLAMA_BASE_URL` | For Ollama | Trusted Ollama endpoint |
| `OPENAI_COMPATIBLE_BASE_URL` | For compatible API | Trusted compatible endpoint |
| `OPENAI_COMPATIBLE_API_KEY` | Provider-dependent | Compatible endpoint credential |
| `DEBUG` | No | Enables debug logging when `true` |

Never commit `.env`, API keys, credentials, private endpoints, proprietary
prompts, private datasets, or benchmark outputs containing sensitive data.

## Development And Quality Checks

Use the development overlay for FastAPI reloads and Next.js hot module
replacement:

```bash
make dev-build
make dev-up
make migrate
make dev-logs
```

Quality commands run inside the API container:

```bash
make test
make test-unit
make test-integration
make test-eval
make lint
make typecheck
```

Start the base or Qwen stack before running those targets. `make test` uses the
offline test backend and requires no hosted-provider credentials.

GitHub Actions validates the base, development, and local-LLM Compose
configurations; builds the API and dashboard images; and runs pytest, Ruff, and
mypy.

Run `make help` for the complete command list.

## Repository Structure

```text
inferX/
├── alembic/                    # database migrations
├── apps/
│   ├── api/                    # FastAPI routes, settings, DB, middleware
│   └── dashboard/              # Next.js dashboard
├── configs/
│   ├── benchmark_suites/       # repeatable benchmark definitions
│   └── model_profiles/         # display and cost metadata
├── docs/
│   ├── architecture/           # system and provider architecture
│   └── decisions/              # architecture decision records
├── infra/
│   ├── docker/                 # API/dashboard images and Prometheus config
│   ├── docker-compose.yaml     # base stack and local-LLM profile
│   └── docker-compose.dev.yaml # hot-reload overlay
├── packages/
│   ├── benchmarks/             # suite loading, execution, aggregation
│   ├── metrics/                # persistence helpers
│   ├── scheduler/              # request lifecycle timing
│   ├── schemas/                # shared typed contracts
│   └── serving/                # model catalog, factory, provider backends
├── scripts/                    # end-to-end smoke checks
├── tests/                      # unit, integration, and evaluation tests
├── Makefile                    # Docker-only developer commands
└── pyproject.toml              # Python dependencies and tool configuration
```

## Architecture Notes

- [Provider-neutral LLM architecture](docs/architecture/llm-providers.md)
- [Provider-neutral serving decision](docs/decisions/0001-provider-neutral-serving.md)

## Status And Limitations

- InferX is a reference implementation, not a production deployment.
- The Qwen profile validates integration with a real model; its output quality
  and local performance are not representative of every deployment.
- The echo backend is a deterministic test double, not an LLM or a performance
  baseline.
- Cost numbers are estimates from local model-profile metadata, not billing
  records.
- Hosted-provider results depend on model versions, quotas, rate limits,
  endpoint location, and network conditions.
- Authentication, authorization, multi-tenancy, distributed workers, workload
  isolation, and production deployment hardening are outside the current scope.
- Redis is included for future queue/cache experiments; current persisted
  request data uses PostgreSQL. Benchmark history lives in the API process and
  resets when it restarts.

## Project Policies

This repository is published primarily as a portfolio and reference
implementation. External issues and pull requests are not currently accepted.

- [Contributing policy](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [MIT License](LICENSE)

## Maintainer

Maintained by [Prakash Khunti](https://github.com/prkhunti).
