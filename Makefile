.PHONY: help up down build logs logs-api shell-api shell-db migrate db-reset test test-unit \
        test-integration test-eval lint format typecheck bench dev-up dev-down dev-build dev-logs \
        _docker-check

# InferX is a Docker-only project. Every target below dispatches into Docker
# Compose; there is no supported path for running the API, dashboard, worker,
# Postgres, Redis, or Prometheus directly on the host.

COMPOSE     = docker compose -f infra/docker-compose.yaml
COMPOSE_DEV = docker compose -f infra/docker-compose.yaml -f infra/docker-compose.dev.yaml

# ── Preflight ─────────────────────────────────────────────────────────────────

_docker-check:
	@command -v docker >/dev/null 2>&1 || { \
	  echo "Error: 'docker' is not installed or not on PATH."; \
	  echo "InferX runs only inside Docker Compose. Install Docker Desktop or Docker Engine first."; \
	  exit 1; }
	@docker compose version >/dev/null 2>&1 || { \
	  echo "Error: 'docker compose' plugin is not available."; \
	  echo "InferX requires Docker Compose v2 ('docker compose ...'). Install the Compose plugin."; \
	  exit 1; }

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-26s\033[0m %s\n", $$1, $$2}' | sort

# ── Services ──────────────────────────────────────────────────────────────────

up: _docker-check ## Start all services
	$(COMPOSE) up -d

down: _docker-check ## Stop all services
	$(COMPOSE) down

build: _docker-check ## Rebuild all Docker images without cache
	$(COMPOSE) build --no-cache

logs: _docker-check ## Tail logs from all services
	$(COMPOSE) logs -f

logs-api: _docker-check ## Tail API logs only
	$(COMPOSE) logs -f api

# ── Dev (hot-reload) ──────────────────────────────────────────────────────────

dev-up: _docker-check ## Start all services with hot reload
	$(COMPOSE_DEV) up -d

dev-down: _docker-check ## Stop development services
	$(COMPOSE_DEV) down

dev-build: _docker-check ## Build development images
	$(COMPOSE_DEV) build

dev-logs: _docker-check ## Tail development service logs
	$(COMPOSE_DEV) logs -f

# ── Database ──────────────────────────────────────────────────────────────────

migrate: _docker-check ## Run database migrations
	$(COMPOSE) exec api alembic upgrade head

db-reset: _docker-check ## Drop and recreate the database
	$(COMPOSE) exec postgres psql -U inferx -c "DROP DATABASE IF EXISTS inferx;"
	$(COMPOSE) exec postgres psql -U inferx -c "CREATE DATABASE inferx;"
	$(MAKE) migrate

# ── Shells ────────────────────────────────────────────────────────────────────

shell-api: _docker-check ## Open a shell in the API container
	$(COMPOSE) exec api /bin/bash

shell-db: _docker-check ## Open psql in the Postgres container
	$(COMPOSE) exec postgres psql -U inferx -d inferx

# ── Quality ───────────────────────────────────────────────────────────────────

test: _docker-check ## Run the full test suite
	$(COMPOSE) exec api pytest tests/ -v

test-unit: _docker-check ## Run unit tests
	$(COMPOSE) exec api pytest tests/unit -v

test-integration: _docker-check ## Run integration tests
	$(COMPOSE) exec api pytest tests/integration -v

test-eval: _docker-check ## Run evaluation tests
	$(COMPOSE) exec api pytest tests/eval -v

lint: _docker-check ## Run Ruff lint checks
	$(COMPOSE) exec api ruff check apps/ packages/

format: _docker-check ## Format Python code with Ruff
	$(COMPOSE) exec api ruff format apps/ packages/

typecheck: _docker-check ## Run mypy
	$(COMPOSE) exec api mypy apps packages tests

# ── Benchmarks ────────────────────────────────────────────────────────────────

bench: _docker-check ## Run the default benchmark suite
	$(COMPOSE) exec api python -m packages.benchmarks.runner --suite configs/benchmark_suites/default.yaml
