"""Local Ollama model serving backend."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .base import BackendResponse, BaseBackend, StreamChunk
from .exceptions import BackendProviderError


class OllamaBackend(BaseBackend):
    """Generate and stream text through Ollama's native chat API."""

    def __init__(self, base_url: str, timeout_s: float = 120.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout_s,
        )

    async def aclose(self) -> None:
        """Close the Ollama HTTP connection pool."""
        await self._client.aclose()

    async def list_models(self) -> set[str]:
        """Return the model identifiers installed in Ollama."""
        try:
            response = await self._client.get("/api/tags", timeout=2.0)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise BackendProviderError("The local Ollama service is not reachable") from exc
        return {
            str(model["name"])
            for model in payload.get("models", [])
            if isinstance(model, dict) and model.get("name")
        }

    async def generate(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> BackendResponse:
        try:
            response = await self._client.post(
                "/api/chat",
                json=_request_body(prompt, model, temperature, max_tokens, stream=False),
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise BackendProviderError(
                f"Local Ollama model {model!r} could not complete the request"
            ) from exc

        message = payload.get("message", {})
        return BackendResponse(
            text=str(message.get("content", "")),
            prompt_tokens=int(payload.get("prompt_eval_count", 0) or 0),
            completion_tokens=int(payload.get("eval_count", 0) or 0),
        )

    async def stream(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[StreamChunk]:
        try:
            async with self._client.stream(
                "POST",
                "/api/chat",
                json=_request_body(prompt, model, temperature, max_tokens, stream=True),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    payload = json.loads(line)
                    if payload.get("done"):
                        yield StreamChunk(
                            token="",
                            prompt_tokens=int(payload.get("prompt_eval_count", 0) or 0),
                            completion_tokens=int(payload.get("eval_count", 0) or 0),
                        )
                        return
                    token = str(payload.get("message", {}).get("content", ""))
                    if token:
                        yield StreamChunk(token=token)
        except Exception as exc:
            raise BackendProviderError(
                f"Local Ollama model {model!r} could not stream the request"
            ) from exc

        raise BackendProviderError(
            f"Local Ollama model {model!r} ended without usage metadata"
        )


def _request_body(
    prompt: str,
    model: str,
    temperature: float,
    max_tokens: int,
    *,
    stream: bool,
) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": stream,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }
