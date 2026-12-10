# 本地与 CI 共用的检查入口（plan M0）。test 需要先 make up 启动 ClickHouse。
.PHONY: check lint type test unit up down migrate

check: lint type test

lint:
	uv run ruff check .
	uv run ruff format --check .

type:
	uv run mypy

# 测试使用独立库 ticktrace_test（tests/conftest.py），迁移由测试自身执行
test:
	uv run pytest --cov=ticktrace --cov-report=term --cov-fail-under=80

# 不需要数据库的单元测试
unit:
	uv run pytest -m "not integration and not network"

up:
	docker compose -f deploy/docker-compose.yml up -d --wait clickhouse

down:
	docker compose -f deploy/docker-compose.yml down

migrate:
	uv run ticktrace db migrate
