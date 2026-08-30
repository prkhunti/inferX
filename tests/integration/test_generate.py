"""Integration tests for POST /generate."""

from unittest.mock import AsyncMock

from packages.serving import BackendProviderError


async def test_generate_success(client_with_backend):
    client, backend = client_with_backend
    response = await client.post("/generate", json={
        "prompt": "What is 2+2?",
        "model": "gpt-4o-mini",
        "temperature": 0.0,
        "max_tokens": 50,
        "stream": False,
    })
    assert response.status_code == 200
    body = response.json()

    assert body["text"] == "Paris is the capital of France."
    assert "request_id" in body
    assert body["provider"] == "openai"
    assert body["model"] == "gpt-4o-mini"

    assert body["usage"]["prompt_tokens"] == 20
    assert body["usage"]["completion_tokens"] == 8
    assert body["usage"]["total_tokens"] == 28

    assert body["latency"]["total_latency_ms"] >= 0
    assert body["latency"]["ttft_ms"] >= 0
    assert body["latency"]["queue_ms"] >= 0


async def test_generate_calls_backend_with_correct_params(client_with_backend):
    client, backend = client_with_backend
    await client.post("/generate", json={
        "prompt": "Hello world",
        "provider": "openai",
        "model": "gpt-4o-mini",
        "temperature": 0.5,
        "max_tokens": 128,
        "stream": False,
    })
    backend.generate.assert_called_once_with(
        prompt="Hello world",
        model="gpt-4o-mini",
        temperature=0.5,
        max_tokens=128,
    )


async def test_generate_uses_deployment_default_when_selection_is_omitted(client):
    response = await client.post(
        "/generate",
        json={
            "prompt": "Use the default model",
            "temperature": 0.0,
            "max_tokens": 50,
        },
    )
    assert response.status_code == 200
    assert response.json()["provider"] == "echo"
    assert response.json()["model"] == "echo"


async def test_generate_rejects_model_outside_allowlist(client):
    response = await client.post(
        "/generate",
        json={
            "prompt": "Do not route this",
            "provider": "untrusted",
            "model": "arbitrary-model",
        },
    )
    assert response.status_code == 422
    assert "not enabled" in response.json()["detail"]


async def test_generate_missing_prompt_returns_422(client):
    response = await client.post("/generate", json={
        "model": "gpt-4o-mini",
        "temperature": 0.0,
        "max_tokens": 50,
        "stream": False,
    })
    assert response.status_code == 422


async def test_generate_empty_prompt_returns_422(client):
    response = await client.post("/generate", json={
        "prompt": "",
        "model": "gpt-4o-mini",
        "temperature": 0.0,
        "max_tokens": 50,
        "stream": False,
    })
    assert response.status_code == 422


async def test_generate_provider_error_returns_502_with_clean_message(client_with_backend):
    """Normalized provider errors should surface without raw SDK details."""
    client, backend = client_with_backend
    backend.generate = AsyncMock(
        side_effect=BackendProviderError(
            "OpenAI model could not complete the request"
        )
    )

    response = await client.post("/generate", json={
        "prompt": "test",
        "model": "gpt-4o-mini",
        "temperature": 0.0,
        "max_tokens": 50,
        "stream": False,
    })
    assert response.status_code == 502
    assert response.json()["detail"] == "OpenAI model could not complete the request"


async def test_generate_generic_error_returns_502(client_with_backend):
    client, backend = client_with_backend
    backend.generate = AsyncMock(side_effect=RuntimeError("unexpected failure"))

    response = await client.post("/generate", json={
        "prompt": "test",
        "model": "gpt-4o-mini",
        "temperature": 0.0,
        "max_tokens": 50,
        "stream": False,
    })
    assert response.status_code == 502
    assert response.json()["detail"] == "Inference provider failed"
