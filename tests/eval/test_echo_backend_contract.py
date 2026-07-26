"""Offline contract evaluation for the deterministic echo backend."""

from __future__ import annotations

from packages.serving.echo_backend import EchoBackend


async def test_echo_generate_returns_text_and_consistent_usage() -> None:
    backend = EchoBackend()

    response = await backend.generate(
        prompt="Measure this local inference request.",
        model="echo",
        temperature=0.0,
        max_tokens=60,
    )

    assert response.text.strip()
    assert response.prompt_tokens > 0
    assert response.completion_tokens == 20


async def test_echo_stream_ends_with_usage_sentinel() -> None:
    backend = EchoBackend()

    chunks = [
        chunk
        async for chunk in backend.stream(
            prompt="Stream this local inference request.",
            model="echo",
            temperature=0.0,
            max_tokens=60,
        )
    ]

    assert chunks
    assert all(not chunk.is_final for chunk in chunks[:-1])
    assert "".join(chunk.token for chunk in chunks[:-1]).strip()
    assert chunks[-1].is_final
    assert chunks[-1].token == ""
    assert chunks[-1].prompt_tokens is not None
    assert chunks[-1].completion_tokens == 20
