#!/usr/bin/env python3
"""Exercise the complete InferX pipeline with offline echo or local Qwen."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from typing import Any


def _json_request(
    method: str,
    url: str,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"{method} {url} failed ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"{method} {url} failed: {exc.reason}") from exc


def _stream_request(url: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    events: list[dict[str, Any]] = []
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            for raw_line in response:
                line = raw_line.decode().strip()
                if not line.startswith("data: "):
                    continue
                payload = line[6:]
                if payload == "[DONE]":
                    break
                events.append(json.loads(payload))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"POST {url} failed ({exc.code}): {detail}") from exc
    return events


def _wait_for_trace(api_url: str, request_id: str, provider: str, model: str) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            trace = _json_request("GET", f"{api_url}/requests/{request_id}")
        except RuntimeError:
            time.sleep(0.25)
            continue
        if (trace.get("provider"), trace.get("model")) != (provider, model):
            raise RuntimeError(f"Unexpected provider or model in trace {request_id}")
        if metric := trace.get("metric"):
            if metric.get("success") is not True:
                raise RuntimeError(f"Request trace {request_id} did not record a success")
            return
        time.sleep(0.25)
    raise RuntimeError(f"Request trace {request_id} was not persisted")


def _wait_for_benchmark(api_url: str, run_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        run = _json_request("GET", f"{api_url}/benchmarks/{run_id}")
        if run["status"] == "completed":
            return _json_request("GET", f"{api_url}/benchmarks/{run_id}/results")
        if run["status"] == "failed":
            raise RuntimeError(f"Benchmark failed: {run.get('error')}")
        time.sleep(1)
    raise RuntimeError(f"Benchmark {run_id} did not complete within 300 seconds")


def run(api_url: str, model: str, provider: str) -> None:
    """Run health, catalog, sync, stream, persistence, and benchmark checks."""
    base_url = api_url.rstrip("/")
    health = _json_request("GET", f"{base_url}/health")
    if health.get("status") != "ok":
        raise RuntimeError(f"API is not healthy: {health}")

    catalog = _json_request("GET", f"{base_url}/models")
    model_id = f"{provider}::{model}"
    choice = next(
        (item for item in catalog["models"] if item["id"] == model_id),
        None,
    )
    if choice is None:
        raise RuntimeError(f"{model_id} is not in the server model allowlist")
    if not choice["configured"]:
        raise RuntimeError(choice.get("detail") or f"{model_id} is unavailable")

    request_body = {
        "prompt": "In one sentence, explain why first-token latency matters.",
        "provider": provider,
        "model": model,
        "temperature": 0.0,
        "max_tokens": 48,
        "stream": False,
    }
    generated = _json_request("POST", f"{base_url}/generate", request_body)
    if (generated.get("provider"), generated.get("model")) != (provider, model):
        raise RuntimeError("The generation response used a different provider or model")
    if not generated.get("text"):
        raise RuntimeError("The generation response was empty")
    _wait_for_trace(base_url, generated["request_id"], provider, model)

    stream_events = _stream_request(
        f"{base_url}/stream",
        {**request_body, "stream": True},
    )
    if not any(event.get("token") for event in stream_events):
        raise RuntimeError("Streaming response did not emit any tokens")
    completion = next((event for event in stream_events if event.get("done")), None)
    if not completion or (completion.get("provider"), completion.get("model")) != (provider, model):
        raise RuntimeError("Streaming response did not confirm the selected provider and model")
    _wait_for_trace(base_url, completion["request_id"], provider, model)

    benchmark = _json_request(
        "POST",
        f"{base_url}/benchmarks/run",
        {
            "suite": {
                "name": f"{provider}_full_app_smoke",
                "provider": provider,
                "model": model,
                "concurrency_levels": [1],
                "prompt_lengths": [50],
                "output_lengths": [32],
                "streaming": [False, True],
                "runs_per_case": 1,
                "temperature": 0.0,
            }
        },
    )
    results = _wait_for_benchmark(base_url, benchmark["id"])
    cases = results.get("cases", [])
    if len(cases) != 2 or any(case["successful_requests"] != 1 for case in cases):
        raise RuntimeError(f"Unexpected benchmark results: {results}")

    print(
        json.dumps(
            {
                "status": "ok",
                "provider": provider,
                "model": model,
                "request_id": generated["request_id"],
                "stream_request_id": completion["request_id"],
                "benchmark_id": benchmark["id"],
                "benchmark_cases": len(cases),
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--provider", choices=["ollama", "echo"], default="ollama")
    parser.add_argument("--model", default="qwen2.5:1.5b-instruct")
    args = parser.parse_args()
    run(args.api_url, args.model, args.provider)


if __name__ == "__main__":
    main()
