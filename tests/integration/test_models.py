"""Integration tests for GET /models."""

import pytest

from packages.schemas.model_profile import ModelProfile


async def test_models_returns_catalog(client):
    response = await client.get("/models")
    assert response.status_code == 200
    body = response.json()
    assert body["default"] == {"provider": "echo", "model": "echo"}
    assert isinstance(body["models"], list)
    assert any(model["id"] == "ollama::qwen2.5:1.5b-instruct" for model in body["models"])


async def test_models_with_registered_profile(client):
    """Register a profile directly on the module-level registry and verify it appears."""
    from packages.schemas.model_profile import model_registry

    original = model_registry._profiles.get("gpt-4o-mini")
    profile = ModelProfile(
        name="gpt-4o-mini",
        provider="openai",
        model_id="gpt-4o-mini",
        parameter_size="~1B",
        backend_type="openai",
        max_context_tokens=4096,
        max_output_tokens=1024,
        cost_per_1k_input_tokens=0.001,
        cost_per_1k_output_tokens=0.002,
    )
    model_registry._profiles["gpt-4o-mini"] = profile

    try:
        response = await client.get("/models")
        assert response.status_code == 200
        models = response.json()["models"]
        test_entry = next(m for m in models if m["id"] == "openai::gpt-4o-mini")
        assert test_entry["name"] == "gpt-4o-mini"
        assert test_entry["provider"] == "openai"
        assert test_entry["model"] == "gpt-4o-mini"
        assert test_entry["configured"] is True
        assert test_entry["cost_per_1k_input_tokens"] == 0.001
        assert test_entry["cost_per_1k_output_tokens"] == 0.002
    finally:
        if original is None:
            model_registry._profiles.pop("gpt-4o-mini", None)
        else:
            model_registry._profiles["gpt-4o-mini"] = original


async def test_model_profile_estimate_cost():
    """Unit-level: ModelProfile.estimate_cost returns correct USD value."""
    profile = ModelProfile(
        name="m",
        provider="openai",
        model_id="gpt-4o-mini",
        cost_per_1k_input_tokens=0.15,   # $0.15 / 1k
        cost_per_1k_output_tokens=0.60,  # $0.60 / 1k
    )
    # 1000 input + 500 output
    cost = profile.estimate_cost(prompt_tokens=1000, completion_tokens=500)
    expected = (1000 / 1000) * 0.15 + (500 / 1000) * 0.60
    assert cost == pytest.approx(expected, abs=1e-8)


async def test_model_profile_zero_cost():
    profile = ModelProfile(
        name="free",
        provider="local",
        model_id="llama-3",
        cost_per_1k_input_tokens=0.0,
        cost_per_1k_output_tokens=0.0,
    )
    assert profile.estimate_cost(100, 100) == 0.0
