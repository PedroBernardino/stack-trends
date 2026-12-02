.DEFAULT_GOAL := help
.PHONY: help install up down logs psql fmt lint test build check

help: ## Show available targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-10s %s\n", $$1, $$2}'

install: ## Install dependencies and git hooks
	uv sync
	uv run pre-commit install

up: ## Start Postgres + pgvector and wait until it is healthy
	docker compose up -d --wait

down: ## Stop containers (data volume is kept)
	docker compose down

logs: ## Follow container logs
	docker compose logs -f

psql: ## Open a psql shell in the database container
	docker compose exec db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

fmt: ## Format code and apply safe lint fixes
	uv run ruff format .
	uv run ruff check --fix .

lint: ## Check formatting, lint and types
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy

test: ## Run tests
	uv run pytest

build: ## Build the sdist and wheel
	uv build

check: lint test build ## Everything CI runs
