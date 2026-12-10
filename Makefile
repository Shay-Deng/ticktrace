# 本地与 CI 共用的检查入口（design §10、plan M0）
.PHONY: check lint type test itest up down migrate

check: lint type test

lint:
	uv run ruff check .
	uv run ruff format --check .

type:
	uv run mypy

test:
	uv run pytest --cov=ticktrace --cov-report=term --cov-fail-under=80

# 需要运行中的 ClickHouse
itest:
	uv run pytest -m integration

up:
	docker compose -f deploy/docker-compose.yml up -d clickhouse

down:
	docker compose -f deploy/docker-compose.yml down

migrate:
	uv run ticktrace db migrate
