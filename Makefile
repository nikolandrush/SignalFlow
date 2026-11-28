.PHONY: install test lint typecheck up down logs migrate revision run

install:
	uv sync --extra dev

test:
	uv run pytest

lint:
	uv run ruff check src tests alembic

typecheck:
	uv run mypy src

up:
	docker compose up -d postgres qdrant

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	uv run alembic upgrade head

revision:
	uv run alembic revision --autogenerate -m "$(msg)"

run:
	uv run uvicorn signalflow.main:app --reload --port 8000
