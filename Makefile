.PHONY: install lint type test eval ci up down

install:
	uv sync --all-groups

lint:
	uv run --locked ruff check src tests
	uv run --locked ruff format --check src tests

type:
	uv run --locked mypy --strict src tests

test:
	LLM_PROVIDER=fake EMBEDDING_PROVIDER=fake uv run --locked pytest tests/unit

eval:
	LLM_PROVIDER=fake EMBEDDING_PROVIDER=fake uv run --locked pytest tests/evals
	LLM_PROVIDER=fake EMBEDDING_PROVIDER=fake uv run --locked python eval/run_eval.py

ci: lint type test eval

up:
	docker compose up -d db

down:
	docker compose down
