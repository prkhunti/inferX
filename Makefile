.PHONY: help up up-build down down-v build logs logs-api shell-api shell-db db-shell \
        migrate migrate-new db-reset test test-unit test-integration test-eval lint format \
        typecheck clean bench dev dev-up dev-down dev-build dev-logs qwen-up qwen-pull \
        qwen-down qwen-logs qwen-smoke smoke _docker-check

# InferX is a Docker-only project. Every target below dispatches into Docker
# Compose; there is no supported path for running the API, dashboard, worker,
# Postgres, Redis, or Prometheus directly on the host.

ENV_FILE     := $(if $(wildcard .env),.env,.env.example)
COMPOSE      := docker compose --env-file $(ENV_FILE) -f infra/docker-compose.yaml
COMPOSE_DEV  := $(COMPOSE) \
                              -f infra/docker-compose.dev.yaml
COMPOSE_QWEN := $(COMPOSE) --profile local-llm
QWEN_MODEL   ?= qwen2.5:1.5b-instruct

# ── Preflight ─────────────────────────────────────────────────────────────────

_docker-check: ## Verify Docker and Compose are available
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

up-build: _docker-check ## Rebuild and start all services
	$(COMPOSE) up -d --build --wait

down: _docker-check ## Stop all services
	$(COMPOSE) down

down-v: _docker-check ## Stop services and remove data volumes
	$(COMPOSE_QWEN) down -v

build: _docker-check ## Rebuild all Docker images without cache
	$(COMPOSE) build --no-cache

logs: _docker-check ## Tail logs from all services
	$(COMPOSE) logs -f

logs-api: _docker-check ## Tail API logs only
	$(COMPOSE) logs -f api

# ── Free local Qwen ───────────────────────────────────────────────────────────

qwen-pull: _docker-check ## Pull the configured free Qwen model into Ollama
	QWEN_MODEL=$(QWEN_MODEL) $(COMPOSE_QWEN) up -d ollama
	QWEN_MODEL=$(QWEN_MODEL) $(COMPOSE_QWEN) run --rm ollama-pull

qwen-up: qwen-pull ## Build and start the complete stack with local Qwen
	LLM_PROVIDER=ollama LLM_MODEL=$(QWEN_MODEL) \
	QWEN_MODEL=$(QWEN_MODEL) $(COMPOSE_QWEN) up -d --build --wait api dashboard prometheus ollama
	$(COMPOSE_QWEN) exec -T api alembic upgrade head

smoke: _docker-check ## Verify offline echo generation, streaming, traces and benchmarks
	$(COMPOSE) exec -T api python scripts/smoke_pipeline.py --provider echo --model echo

qwen-smoke: _docker-check ## Test sync, streaming, metrics, and benchmarks with Qwen
	$(COMPOSE_QWEN) exec -T api python scripts/smoke_pipeline.py \
	  --api-url http://localhost:8000 --model $(QWEN_MODEL)

qwen-logs: _docker-check ## Tail API, dashboard, and Ollama logs
	$(COMPOSE_QWEN) logs -f api dashboard ollama

qwen-down: _docker-check ## Stop the Qwen stack without deleting model data
	$(COMPOSE_QWEN) down

# ── Dev (hot-reload) ──────────────────────────────────────────────────────────

dev-up: _docker-check ## Start all services with hot reload
	$(COMPOSE_DEV) up -d

dev: dev-up ## Start the development stack

dev-down: _docker-check ## Stop development services
	$(COMPOSE_DEV) down

dev-build: _docker-check ## Build development images
	$(COMPOSE_DEV) build

dev-logs: _docker-check ## Tail development service logs
	$(COMPOSE_DEV) logs -f

# ── Database ──────────────────────────────────────────────────────────────────

migrate: _docker-check ## Run database migrations
	$(COMPOSE) exec -T api alembic upgrade head

migrate-new: _docker-check ## Create a migration (usage: make migrate-new MSG="add table")
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(MSG)"

db-reset: _docker-check ## Drop and recreate the database
	$(COMPOSE) exec postgres psql -U inferx -c "DROP DATABASE IF EXISTS inferx;"
	$(COMPOSE) exec postgres psql -U inferx -c "CREATE DATABASE inferx;"
	$(MAKE) migrate

# ── Shells ────────────────────────────────────────────────────────────────────

shell-api: _docker-check ## Open a shell in the API container
	$(COMPOSE) exec api /bin/bash

shell-db: _docker-check ## Open psql in the Postgres container
	$(COMPOSE) exec postgres psql -U inferx -d inferx

db-shell: shell-db ## Open psql in the Postgres container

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
	$(COMPOSE) exec api ruff check apps packages tests alembic scripts

format: _docker-check ## Format Python code with Ruff
	$(COMPOSE) exec api ruff format apps packages tests alembic scripts

typecheck: _docker-check ## Run mypy
	$(COMPOSE) exec api mypy apps packages tests

clean: _docker-check ## Remove Python cache files
	$(COMPOSE) exec api find apps packages tests alembic scripts \
	  -type d -name __pycache__ -prune -exec rm -rf {} +
	$(COMPOSE) exec api find apps packages tests alembic scripts \
	  -type f -name "*.pyc" -delete

# ── Benchmarks ────────────────────────────────────────────────────────────────

bench: _docker-check ## Run the default benchmark suite
	$(COMPOSE) exec api python -m packages.benchmarks.runner --suite configs/benchmark_suites/default.yaml
