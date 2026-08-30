# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Docker-only policy

InferX runs **only inside Docker Compose**. There is no supported path for
installing or running the API, dashboard, worker, Postgres, Redis, or
Prometheus directly on the host.

This overrides the "keep host dev helper scripts in `scripts/`" guidance
in the global `~/.claude/CLAUDE.md` for this repo specifically. Concretely:

- Do **not** add `scripts/api-dev.sh`, `scripts/dashboard-dev.sh`, or any
  other helper that boots a service outside the Compose stack.
- Do **not** add host-localhost defaults to `.env.example`, `apps/api/config.py`,
  or any other settings module — defaults must use the Compose service
  hostnames (`postgres`, `redis`, `api`).
- Do **not** document a `pip install -e ".[dev]"` / `npm run dev` host
  workflow in the README or anywhere else. The `pyproject.toml` exists so
  the Docker images can install the package; it is not a host install path.
- New `Makefile` targets that touch the running stack must depend on the
  `_docker-check` preflight (which verifies `docker` and the `docker compose`
  v2 plugin are both available) so the command fails cleanly if Docker is
  missing.
- New services must ship with a Dockerfile under `infra/docker/` and a
  service entry in `infra/docker-compose.yaml` (plus a `*.dev.yaml` overlay
  if hot reload is needed) before any code lands.

## Build, lint, test (all run inside Docker)

```bash
make build              # build all images
make up / make down     # start / stop the prod stack
make dev-up / make dev-down  # start / stop the dev stack (hot reload)
make migrate            # alembic upgrade head inside the api container
make test               # pytest inside the api container
make test-unit          # tests/unit only
make test-integration   # tests/integration only
make lint               # ruff check
make format             # ruff format
make typecheck          # mypy
```

## Tech stack

- Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic
- Frontend: Next.js 14 (App Router), React, TypeScript, Tailwind
- Data: PostgreSQL 16, Redis 7
- Observability: Prometheus, structured JSON logging
- Tooling: Docker Compose v2, pytest, ruff, mypy

## Layout

- `apps/api` — FastAPI app, routers, settings, DB wiring, middleware, metrics
- `apps/dashboard` — Next.js dashboard
- `apps/worker` — async worker service (scaffolding)
- `packages/` — shared libraries (`serving`, `benchmarks`, `scheduler`,
  `metrics`, `schemas`, `clients`)
- `configs/` — benchmark suites and model profiles (YAML)
- `infra/` — `docker-compose.yaml`, `docker-compose.dev.yaml`, Dockerfiles
  under `infra/docker/`, Prometheus config
- `alembic/` — DB migrations
- `tests/` — `unit/`, `integration/`, `eval/`
