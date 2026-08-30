# Provider-neutral LLM architecture

## Goal

Allow API and dashboard users to choose among models enabled by the deployment
without coupling inference or benchmarks to one vendor, accepting arbitrary
provider endpoints, or exposing credentials to the browser.

## Request flow

```text
Dashboard model selector
        |
        | GET /models
        v
Server-controlled ModelCatalog
        |
        | POST /generate, /stream, or /benchmarks/run
        v
ModelCatalog.resolve(provider, model)
        |
        v
BackendFactory.get(provider)
        |
        +-- OpenAIBackend
        +-- AnthropicBackend
        +-- OllamaBackend (free local Qwen)
        +-- OpenAIBackend (trusted compatible endpoint)
        +-- EchoBackend (deterministic tests)
        |
        v
Normalized text, token usage, streaming chunks, and provider/model audit data
```

## Boundaries

- `packages/serving/catalog.py` validates the server model allowlist.
- `packages/serving/factory.py` owns provider construction and credentials.
- Provider modules implement one asynchronous generation and streaming contract.
- `apps/api/config.py` owns defaults, credentials, and trusted endpoints.
- `apps/api/routers/models.py` exposes identifiers, metadata, and availability.
- Generation, streaming, benchmarks, metrics, and request traces persist the
  resolved provider and model.

The browser receives identifiers and availability only. It never receives
provider keys or endpoint configuration.

## Selection safety

`LLM_ALLOWED_MODELS` is a comma-separated list of `provider::model` pairs. The
deployment default and every user selection must be in that list. Model-only
requests remain supported when the identifier maps to exactly one allowlisted
provider.

Requests cannot supply an API key or base URL. Adding an OpenAI-compatible
endpoint is a deployment configuration change.

## Free local pipeline

`make qwen-up` enables the optional Compose `local-llm` profile, starts Ollama,
pulls `qwen2.5:1.5b-instruct`, uses Qwen as the default, builds the stack, and
applies migrations.

`make qwen-smoke` verifies:

1. API health and model discovery.
2. Synchronous Qwen generation.
3. Provider/model-aware request persistence and metrics.
4. Qwen token streaming over SSE.
5. Synchronous and streaming benchmark execution.

The echo backend remains the fast, deterministic CI path. Qwen is the real,
free LLM integration path.
