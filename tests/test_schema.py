"""表结构文件与命令行（design §5.2）。"""

from __future__ import annotations

import pytest

from ticktrace import cli
from ticktrace.store.clickhouse import schema_files, split_statements

EXPECTED_TABLES = {
    "trades",
    "book_deltas",
    "ingest_batches",
    "gaps",
    "book_checks",
    "book_resyncs",
    "clock_offsets",
    "collector_events",
    "candles_1m",
    "book_l1",
    "reconcile_daily",
    "latency_daily",
    "dq_results",
    "dq_quarantine",
    "ashare_daily",
    "ashare_adj_factor",
    "ashare_daily_adj",
    "archive_stage",
    "security_master_hist",
    "index_members",
    "trade_calendar",
}


def test_schema_files_sorted_and_complete() -> None:
    files = schema_files()
    names = [n for n, _ in files]
    assert names == sorted(names)
    created = set()
    for _, sql in files:
        for stmt in split_statements(sql):
            # 后续迁移只允许建新表或幂等地加列（006 起）
            if stmt.startswith("ALTER TABLE "):
                assert " ADD COLUMN IF NOT EXISTS " in stmt
                continue
            assert stmt.startswith("CREATE TABLE IF NOT EXISTS ")
            created.add(stmt.split()[5])
    assert created == EXPECTED_TABLES


def test_split_statements_skips_comments() -> None:
    assert split_statements("-- a;b\nSELECT 1;\n\nSELECT 2;") == ["SELECT 1", "SELECT 2"]


def test_cli_requires_command() -> None:
    with pytest.raises(SystemExit):
        cli.main([])
