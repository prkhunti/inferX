# ADR 0001: Provider-neutral model serving

Status: accepted

## Context

InferX previously chose one process-wide backend through `BACKEND_TYPE`.
Requests accepted arbitrary model strings, so the dashboard appeared to offer
model choice while every request still used the same provider client.

## Decision

Use a server-controlled `provider::model` allowlist and resolve each inference
or benchmark request through a provider-neutral backend factory.

Support OpenAI, Anthropic, local Ollama, one trusted OpenAI-compatible endpoint,
and the existing echo test backend. Keep credentials and endpoint URLs entirely
in deployment settings. Persist the resolved provider with request metrics.

Use local Qwen through Ollama as the free real-model system test and echo as the
deterministic unit/integration test backend.

## Consequences

- Users can select their preferred enabled LLM in the dashboard.
- Generation, streaming, benchmarking, metrics, and comparisons use the same
  provider/model identity.
- New providers implement `BaseBackend` and are registered in `BackendFactory`.
- Deployment operators explicitly control which models are exposed.
- The optional Qwen path requires a model download and sufficient local memory.
