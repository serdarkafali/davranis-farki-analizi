# Common commands. On Windows without make, run the `uv run ...` commands directly.
.PHONY: setup check test format services

setup:          ## Install dependencies and enable pre-commit hooks
	uv sync --group dev
	uv run pre-commit install

check:          ## Same checks as CI: lint, format, types
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

test:           ## Unit tests
	uv run pytest -m "not integration"

format:         ## Fix formatting
	uv run ruff check --fix .
	uv run ruff format .

services:       ## Start database, panel and fake network (main machine)
	docker compose --profile merkez --profile ag up -d --build
