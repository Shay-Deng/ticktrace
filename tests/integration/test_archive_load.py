"""归档导入、幂等、重建、逐行回指（G1、G4），使用合成的小归档，在真实 ClickHouse 上运行。"""

from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ticktrace.pipeline.load_archive import load_day
from ticktrace.pipeline.rebuild import check_lineage, drop_day, rebuild_trades_day
from ticktrace.raw.store import store_blob
from ticktrace.sources.okx.archive import archive_rel_path
from ticktrace.store.checksums import trade_checksum
from ticktrace.store.clickhouse import connect, migrate

pytestmark = pytest.mark.integration

INST = "TEST-USDT"
DAY = date(2026, 1, 2)
# 2026-01-02 00:00:00 UTC+8 的毫秒时间戳
DAY_START_MS = 1_767_283_200_000


def make_archive(tmp: Path, n: int, bad_rows: int = 0, artifact_rows: int = 0) -> Path:
    lines = ["instrument_name,trade_id,side,price,size,created_time,source"]
    for i in range(n):
        size = "0.5"
        if i < artifact_rows:
            size = "0.0021595299999999998"
        elif i < artifact_rows + bad_rows:
            size = "0.123456789"
        side = "buy" if i % 2 else "sell"
        lines.append(f"{INST},{1000 + i},{side},{100 + i % 7}.5,{size},{DAY_START_MS + i * 1000},0")
    path = tmp / "a.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{INST}-trades-{DAY}.csv", "\n".join(lines) + "\n")
    return path


@pytest.fixture
def client() -> Any:
    migrate()
    c = connect()
    drop_day(c, INST, DAY)
    c.command("DELETE FROM dq_quarantine WHERE target = 'trades' AND row_json LIKE '%TEST-USDT%'")
    return c


def test_load_idempotent_rebuild_lineage(client: Any, tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    store_blob(
        raw,
        archive_rel_path(INST, DAY),
        make_archive(tmp_path, 2500, bad_rows=3, artifact_rows=2),
        {"recv_ns": 1_767_300_000_000_000_000},
    )
    rep = load_day(client, raw, INST, DAY, batch_rows=1000)
    assert (rep.batches_total, rep.rows_inserted, rep.rows_quarantined, rep.rows_normalized) == (
        3,
        2497,
        3,
        2,
    )
    assert rep.quarantine_reasons == {"precision": 3, "float_artifact": 2}
    first = trade_checksum(client, INST, DAY)
    assert (first.rows, first.min_id, first.max_id) == (2497, 1000, 3499)

    again = load_day(client, raw, INST, DAY, batch_rows=1000)
    assert again.batches_skipped == 3
    forced = load_day(client, raw, INST, DAY, batch_rows=1000, ignore_batch_log=True)
    assert forced.rows_inserted == 2497
    second = trade_checksum(client, INST, DAY)
    assert second.same_content(first)
    assert second.lineage == first.lineage

    drop_day(client, INST, DAY)
    assert trade_checksum(client, INST, DAY).rows == 0
    assert rebuild_trades_day(client, raw, INST, DAY) == 2497
    third = trade_checksum(client, INST, DAY)
    assert third.same_content(first)
    assert third.lineage == first.lineage

    check = check_lineage(client, raw, INST, DAY, sample=300, seed=1)
    assert (check.sampled, check.matched, check.mismatches) == (300, 300, [])
    drop_day(client, INST, DAY)
