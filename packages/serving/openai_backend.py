from __future__ import annotations

from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from .base import BackendResponse, BaseBackend, StreamChunk
from .exceptions import BackendProviderError


class OpenAIBackend(BaseBackend):
    """OpenAI-compatible backend (works with OpenAI, Together, Groq, etc.)."""

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_s,
        )

    async def aclose(self) -> None:
        """Close the OpenAI-compatible HTTP connection pool."""
        await self._client.close()

    async def generate(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> BackendResponse:
        try:
            response = await self._client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
                stream=False,
            )
        except Exception as exc:
            raise BackendProviderError(
                f"OpenAI-compatible model {model!r} could not complete the request"
            ) from exc

        choice = response.choices[0]
        usage = response.usage
        prompt_tokens = usage.prompt_tokens if usage is not None else 0
        completion_tokens = usage.completion_tokens if usage is not None else 0

        return BackendResponse(
            text=choice.message.content or "",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    async def stream(
        self,
        prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[StreamChunk]:
        """Yield token StreamChunks, followed by a final chunk carrying usage stats.

        Uses stream_options={"include_usage": True} so the API returns a usage
        object on the last chunk instead of requiring a separate call.
        """
        try:
            response = await self._client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
                stream_options={"include_usage": True},
            )

            async for chunk in response:
                # Final chunk carries usage and usually has an empty choices list.
                if chunk.usage is not None:
                    yield StreamChunk(
                        token="",
                        prompt_tokens=chunk.usage.prompt_tokens,
                        completion_tokens=chunk.usage.completion_tokens,
                    )
                    return

                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta.content
                if delta:
                    yield StreamChunk(token=delta)
        except Exception as exc:
            raise BackendProviderError(
                f"OpenAI-compatible model {model!r} could not stream the request"
            ) from exc
