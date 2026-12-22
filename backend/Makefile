-include .env
export

APP_PORT ?= 3100

.PHONY: install run test lint format migrate-up migrate-test import-wiki

install:
	uv sync --quiet

run: install
	uv run uvicorn --factory app.main:create_app --port $(APP_PORT) --reload

test: install migrate-test
	uv run pytest

lint: install
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

format: install
	uv run ruff check --fix .
	uv run ruff format .

migrate-up: install
	uv run alembic upgrade head

import-wiki: migrate-up
	uv run python -m app.import_wiki

migrate-test: install
	@DATABASE_URL="$(TEST_DATABASE_URL)" uv run alembic upgrade head
