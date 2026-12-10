"""每日对账（design §7.4，G2）：合成归档 + 构造的实时数据，在测试库 ClickHouse 上运行。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ticktrace.core import SCALE, Lineage, Side, Source, Trade
from ticktrace.pipeline.rebuild import drop_day
from ticktrace.pipeline.reconcile import reconcile_day
from ticktrace.raw.store import store_blob
from ticktrace.sources.okx.archive import archive_rel_path
from ticktrace.store.clickhouse import connect, migrate
from ticktrace.store.rows import TRADE_COLUMNS, trade_rows

from .test_archive_load import DAY, DAY_START_MS, INST, make_archive

pytestmark = pytest.mark.integration


@pytest.fixture
def client() -> Any:
    migrate()
    c = connect()
    drop_day(c, INST, DAY)
    c.command("DELETE FROM dq_quarantine WHERE target = 'trades' AND row_json LIKE '%TEST-USDT%'")
    c.command("DELETE FROM reconcile_daily WHERE inst_id = {i:String}", parameters={"i": INST})
    return c


def _archive(tmp: Path, n: int) -> Path:
    raw = tmp / "raw"
    store_blob(raw, archive_rel_path(INST, DAY), make_archive(tmp, n), {"recv_ns": 1_767_300_000_000_000_000})
    return raw


def _live(trade_id: int, source: Source, price_bump: int = 0) -> Trade:
    # 与 make_archive 生成规则一致：第 i 笔价格 100 + i % 7 + 0.5，数量 0.5，奇数为买
    i = trade_id - 1000
    px = (100 + i % 7) * SCALE + SCALE // 2 + price_bump
    side = Side.BUY if i % 2 else Side.SELL
    lin = Lineage(source, "test-conn", f"okx/ws/test/{trade_id}", trade_id)
    return Trade("okx", INST, trade_id, px, SCALE // 2, side, DAY_START_MS + i * 1000, 1, lin)


def _insert(client: Any, trades: list[Trade]) -> None:
    client.insert("trades", trade_rows(trades, "test-live"), column_names=list(TRADE_COLUMNS))


def test_reconcile_live_gaps_mismatch_and_fill(client: Any, tmp_path: Path) -> None:
    raw = _archive(tmp_path, 100)
    ws = [_live(t, Source.WS) for t in range(1000, 1080) if not 1040 <= t <= 1044 and t != 1050]
    ws.append(_live(1050, Source.WS, price_bump=1))
    rest = [_live(t, Source.REST) for t in range(1080, 1090)]
    _insert(client, ws + rest)

    r = reconcile_day(client, raw, INST, DAY)
    assert (r.archive_count, r.archive_first, r.archive_last) == (100, 1000, 1099)
    assert (r.ws_count, r.live_count) == (75, 85)
    assert (r.ws_in_archive, r.live_in_archive, r.missing, r.extra, r.mismatched) == (75, 85, 15, 0, 1)
    assert r.missing_ranges == [(1040, 1044), (1090, 1099)]
    assert r.ws_completeness == pytest.approx(0.75)
    assert r.live_completeness == pytest.approx(0.85)
    # 归档补齐后最终完整，但有一笔价格不一致，不能判通过
    assert r.filled_from_archive == 100
    assert (r.db_count, r.db_first, r.db_last, r.completeness) == (100, 1000, 1099, 1.0)
    assert not r.passed

    row = client.query(
        "SELECT missing, mismatched, missing_ranges, live_completeness, passed FROM reconcile_daily FINAL "
        "WHERE inst_id = {i:String} AND trade_date = {d:Date}",
        parameters={"i": INST, "d": DAY},
    ).result_rows
    assert len(row) == 1
    assert row[0][0:2] == (15, 1)
    assert json.loads(row[0][2]) == {"count": 2, "ranges": [[1040, 1044], [1090, 1099]]}
    assert row[0][4] == 0


def test_reconcile_clean_day_passes_and_is_repeatable(client: Any, tmp_path: Path) -> None:
    raw = _archive(tmp_path, 50)
    _insert(client, [_live(t, Source.WS) for t in range(1000, 1050)])
    first = reconcile_day(client, raw, INST, DAY)
    assert (first.ws_completeness, first.missing, first.filled_from_archive) == (1.0, 0, 0)
    assert first.passed
    # 重跑：暂存表先清再写，结果不变
    again = reconcile_day(client, raw, INST, DAY)
    assert again.as_dict() | {"seconds": 0} == first.as_dict() | {"seconds": 0}
    stage = client.query(
        "SELECT count() FROM archive_stage WHERE inst_id = {i:String}", parameters={"i": INST}
    ).result_rows[0][0]
    assert stage == 50


def test_reconcile_extra_live_trade_fails(client: Any, tmp_path: Path) -> None:
    raw = _archive(tmp_path, 20)
    _insert(client, [_live(t, Source.WS) for t in range(1000, 1021)])
    r = reconcile_day(client, raw, INST, DAY)
    assert (r.extra, r.missing, r.db_count) == (1, 0, 21)
    assert r.completeness == 1.0
    assert not r.passed


def test_daily_report_renders_reconcile(client: Any, tmp_path: Path) -> None:
    from ticktrace.ops.daily_report import write_report

    raw = _archive(tmp_path, 30)
    _insert(client, [_live(t, Source.WS) for t in range(1000, 1030) if t not in {1005, 1006, 1020}])
    reconcile_day(client, raw, INST, DAY)
    md = write_report(client, DAY, tmp_path / "reports")
    text = md.read_text(encoding="utf-8")
    assert f"# TickTrace 日报 {DAY}" in text
    assert "| TEST-USDT | 30 | 90.0000% | 90.0000% | 100.0000% | 3 | 0 | 0 | 是 | 是 | 通过 |" in text
    assert "- TEST-USDT：1005–1006, 1020" in text
    doc = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    assert doc["reconcile"][0]["missing"] == 3
