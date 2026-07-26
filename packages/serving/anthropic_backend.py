"""Native Anthropic model serving backend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import anthropic
from anthropic.types import TextBlock

from .base import BackendResponse, BaseBackend, StreamChunk
from .exceptions import BackendProviderError


class AnthropicBackend(BaseBackend):
    """Generate and stream text through Anthropic's Messages API."""

    def __init__(self, api_key: str) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key)

    async def aclose(self) -> None:
        """Close the Anthropic HTTP connection pool."""
        await self._client.close()

    async def generate(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> BackendResponse:
        try:
            response = await self._client.messages.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as exc:
            raise BackendProviderError(
                f"Anthropic model {model!r} could not complete the request"
            ) from exc

        text = "\n".join(
            block.text for block in response.content if isinstance(block, TextBlock)
        )
        return BackendResponse(
            text=text,
            prompt_tokens=int(response.usage.input_tokens),
            completion_tokens=int(response.usage.output_tokens),
        )

    async def stream(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[StreamChunk]:
        try:
            async with self._client.messages.stream(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
            ) as stream:
                async for text in stream.text_stream:
                    if text:
                        yield StreamChunk(token=text)
                final_message: Any = await stream.get_final_message()
        except Exception as exc:
            raise BackendProviderError(
                f"Anthropic model {model!r} could not stream the request"
            ) from exc

        yield StreamChunk(
            token="",
            prompt_tokens=int(final_message.usage.input_tokens),
            completion_tokens=int(final_message.usage.output_tokens),
        )
