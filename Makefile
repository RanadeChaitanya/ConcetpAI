.PHONY: up check contracts

up:
	test -f .env || cp .env.example .env
	docker compose up --build

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run pytest -n 4
	pnpm format:check
	pnpm --filter web lint
	pnpm --filter web typecheck
	pnpm --filter web test

contracts:
	PYTHONPATH=packages uv run python -m contracts.export
