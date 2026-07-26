from __future__ import annotations

from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="Input prompt text")
    provider: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        description="Allowlisted provider; omit with model to use the deployment default",
    )
    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=256,
        description="Provider-specific model ID",
    )
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: int = Field(default=512, gt=0, le=8192, description="Maximum output tokens")
    stream: bool = Field(default=False, description="Enable token streaming")

    model_config = {"json_schema_extra": {"example": {
        "prompt": "Explain dynamic batching in LLM serving in two sentences.",
        "provider": "ollama",
        "model": "qwen2.5:1.5b-instruct",
        "temperature": 0.7,
        "max_tokens": 256,
        "stream": False,
    }}}
