"""迁移命令在真实 ClickHouse 上可重复执行（需要 TICKTRACE_CH_* 指向的实例）。"""

from __future__ import annotations

import pytest

from ticktrace.store.clickhouse import connect, list_tables, migrate

pytestmark = pytest.mark.integration


def test_migrate_idempotent() -> None:
    migrate()
    assert migrate() == []
    tables = set(list_tables(connect()))
    assert {"trades", "book_deltas", "dq_results", "schema_migrations"} <= tables
