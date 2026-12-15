"""Regression checks for the in-process benchmark list."""

from __future__ import annotations

from datetime import UTC, datetime

from apps.api.store import BenchmarkStore
from packages.benchmarks.runner import BenchmarkRun


def test_pending_run_can_be_listed_while_another_run_is_active() -> None:
    store = BenchmarkStore()
    pending = BenchmarkRun()
    active = BenchmarkRun(status="running", started_at=datetime.now(UTC))
    store.save(pending)
    store.save(active)
    assert store.list_all() == [active, pending]
