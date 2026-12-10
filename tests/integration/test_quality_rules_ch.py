"""每条规则在真实 ClickHouse 上的检出数（design §7.1）。

每个测试使用独立的交易对 / 股票代码和远离真实数据的日期，只在这些范围内运行规则，
断言 failed_rows 和写入隔离表的行数精确等于注入数，并检查干净数据检出 0。
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from ticktrace.quality.config import Rule, Scope
from ticktrace.quality.engine import run_rules
from ticktrace.quality.latency import compute_latency, write_latency
from ticktrace.store.clickhouse import connect, migrate

pytestmark = pytest.mark.integration

D = Decimal
# 2001-01-02 是 UTC+8 的交易日；测试成交的时间都落在当天 UTC+8 中午
DAY = date(2001, 1, 2)
NOON = datetime(2001, 1, 2, 4, 0, tzinfo=UTC)

TRADE_COLS = [
    "exchange",
    "inst_id",
    "trade_id",
    "price",
    "size",
    "side",
    "exch_ts",
    "recv_ts",
    "source",
    "batch_id",
    "conn_id",
    "raw_file",
    "raw_offset",
    "ver",
]
BOOK_COLS = ["exchange", "inst_id", "seq_id", "exch_ts", "recv_ts", "bid_px", "bid_sz", "ask_px", "ask_sz"]


@pytest.fixture(scope="module")
def client() -> Any:
    migrate()
    return connect()


@pytest.fixture
def inst() -> str:
    return f"T{uuid.uuid4().hex[:10].upper()}-USDT"


def trade_row(inst: str, tid: int, px: str = "100", sz: str = "1", ms: int = 0, **over: Any) -> list[Any]:
    ts = NOON + timedelta(milliseconds=ms if ms else tid)
    row = {
        "exchange": "okx",
        "inst_id": inst,
        "trade_id": tid,
        "price": D(px),
        "size": D(sz),
        "side": "buy",
        "exch_ts": ts,
        "recv_ts": ts + timedelta(milliseconds=50),
        "source": "ws",
        "batch_id": "b-test",
        "conn_id": f"conn-{inst}",
        "raw_file": "okx/ws/test.jsonl.gz",
        "raw_offset": tid * 100,
        "ver": 1,
    }
    row.update(over)
    return [row[c] for c in TRADE_COLS]


def insert_trades(client: Any, rows: list[list[Any]]) -> None:
    client.insert("trades", rows, column_names=TRADE_COLS)


def run_one(client: Any, kind: str, table: str, params: dict[str, Any], scope: Scope) -> tuple[int, int, int]:
    rule = Rule(f"t_{kind}", table, kind, "error", True, params)
    rep = run_rules(client, [rule], scope)
    (res,) = rep.results
    stored = client.query(
        "SELECT failed_rows, checked_rows FROM dq_results WHERE run_id = {r:String}",
        parameters={"r": rep.run_id},
    ).result_rows
    q = client.query(
        "SELECT count() FROM dq_quarantine WHERE run_id = {r:String}", parameters={"r": rep.run_id}
    ).result_rows[0][0]
    assert stored == [(res.failed_rows, res.checked_rows)]
    return res.checked_rows, res.failed_rows, int(q)


def test_missing_column(client: Any) -> None:
    params = {"columns": ["inst_id", "price", "no_such_col", "another_missing"]}
    assert run_one(client, "missing_column", "trades", params, Scope(DAY, DAY)) == (4, 2, 2)


def test_null_value(client: Any, inst: str) -> None:
    rows = [trade_row(inst, i) for i in range(1, 11)]
    # 注入 3 行空值：价格为 0、数量为 0、原始文件为空串
    rows[2][3] = D(0)
    rows[5][4] = D(0)
    rows[7][11] = ""
    insert_trades(client, rows)
    params = {"columns": ["price", "size", "raw_file"]}
    assert run_one(client, "null_value", "trades", params, Scope(DAY, DAY, (inst,))) == (10, 3, 3)


@pytest.fixture
def merges_stopped(client: Any) -> Iterator[None]:
    # 后台合并会消除物理重复，测试期间暂停 trades 和 ashare_daily 的合并
    client.command("SYSTEM STOP MERGES trades")
    client.command("SYSTEM STOP MERGES ashare_daily")
    yield
    client.command("SYSTEM START MERGES trades")
    client.command("SYSTEM START MERGES ashare_daily")


def test_duplicate_key(client: Any, inst: str, merges_stopped: None) -> None:
    rows = [trade_row(inst, i) for i in range(1, 21)]
    insert_trades(client, rows)
    # 注入：第 3 笔重复导入 2 次、第 9 笔重复导入 1 次，共 3 个物理副本
    insert_trades(client, [rows[2], rows[8]])
    insert_trades(client, [rows[2]])
    checked, failed, q = run_one(client, "duplicate_key", "trades", {}, Scope(DAY, DAY, (inst,)))
    assert (checked, failed, q) == (23, 3, 3)


def test_seq_gap_and_ts_disorder_on_clickhouse(client: Any, inst: str) -> None:
    ids = [i for i in range(1, 31) if i not in (5, 6, 20)]
    rows = [trade_row(inst, i) for i in ids]
    # 注入 1 次时间倒退：第 10 笔的交易所时间早于第 9 笔
    idx = ids.index(10)
    rows[idx][6] = NOON - timedelta(seconds=1)
    insert_trades(client, rows)
    scope = Scope(DAY, DAY, (inst,))
    gap = run_one(client, "seq_gap", "trades", {"group": ["exchange", "inst_id"], "seq": "trade_id"}, scope)
    assert gap == (27, 2, 2)
    dis = {"group": ["conn_id"], "order": ["recv_ts", "raw_file", "raw_offset"], "ts": "exch_ts"}
    # 倒退的那一行 recv_ts 也随之提前（recv = exch + 50ms），按 raw_offset 排序才能复现到达顺序
    dis["order"] = ["raw_file", "raw_offset"]
    assert run_one(client, "ts_disorder", "trades", dis, scope) == (27, 1, 1)


def test_price_and_volume_jump_on_clickhouse(client: Any, inst: str) -> None:
    rows = [trade_row(inst, i, px="100", sz="1") for i in range(1, 41)]
    # 注入：第 15 笔价格尖峰（上冲、回落共 2 次跳变）；第 30 笔成交量 1000（1 次）
    rows[14][3] = D("120")
    rows[29][4] = D("1000")
    insert_trades(client, rows)
    scope = Scope(DAY, DAY, (inst,))
    pj = {"group": ["exchange", "inst_id"], "order": ["trade_id"], "price": "price", "threshold": 0.05}
    assert run_one(client, "price_jump", "trades", pj, scope) == (40, 2, 2)
    vj = {"group": ["exchange", "inst_id"], "order": ["trade_id"], "volume": "size", "window": 10, "k": 100}
    assert run_one(client, "volume_jump", "trades", vj, scope) == (40, 1, 1)


def test_crossed_book(client: Any, inst: str) -> None:
    rows = []
    for s in range(1, 21):
        ts = NOON + timedelta(milliseconds=100 * s)
        rows.append(["okx", inst, s, ts, ts, D("100"), D("1"), D("100.1"), D("1")])
    # 注入：2 次交叉（买一 > 卖一、买一 = 卖一）；一侧为空（0）不算交叉
    rows[4][5] = D("100.2")
    rows[9][7] = D("100")
    rows[12][7] = D("0")
    client.insert("book_l1", rows, column_names=BOOK_COLS)
    scope = Scope(DAY, DAY, (inst,))
    assert run_one(client, "crossed_book", "book_l1", {}, scope) == (20, 2, 2)


def test_latency_raw_and_corrected(client: Any, inst: str) -> None:
    # 一个小时内 100 笔 ws 成交，延迟 1..100 ms；另有 1 笔 archive 成交不计入
    rows = []
    for i in range(1, 101):
        t = datetime(2001, 1, 3, 2, 0, tzinfo=UTC) + timedelta(seconds=i)
        rows.append(trade_row(inst, i, exch_ts=t, recv_ts=t + timedelta(milliseconds=i)))
    rows.append(trade_row(inst, 1000, source="archive"))
    insert_trades(client, rows)
    # 时钟偏差样本取在 2001-01-03 之前：交易所比本机快 7 ms
    client.insert(
        "clock_offsets",
        [[datetime(2001, 1, 3, 1, 59, tzinfo=UTC), 7.0, 30.0]],
        column_names=["ts", "offset_ms", "rtt_ms"],
    )
    out = [r for r in compute_latency(client, date(2001, 1, 3)) if r.inst_id == inst]
    assert len(out) == 1
    r = out[0]
    assert (r.hour, r.samples, r.max_ms, r.offset_samples) == (10, 100, 100.0, 100)
    # quantileExact 不插值：取排序后下标 ⌊n·q⌋ 的元素，1..100 的 P50 是 51、P99 是 100
    assert (r.p50_ms, r.p90_ms, r.p99_ms, r.p999_ms) == (51.0, 91.0, 100.0, 100.0)
    assert (r.p50_corr_ms, r.max_corr_ms, r.offset_ms) == (58.0, 107.0, 7.0)
    write_latency(client, out)
    n = client.query(
        "SELECT count() FROM latency_daily FINAL WHERE inst_id = {i:String}", parameters={"i": inst}
    ).result_rows[0][0]
    assert n == 1


def test_many_violations_fetched_in_chunks(client: Any, inst: str) -> None:
    # 回归：违规行数超过回表分块大小时（真实数据上曾一次带 10,000 个键，超出 HTTP 表单字段长度上限），
    # 隔离表仍要写满、检出数仍精确
    n = 1_500
    rows = [trade_row(inst, i, px="100" if i % 2 else "200") for i in range(1, n + 1)]
    insert_trades(client, rows)
    scope = Scope(DAY, DAY, (inst,))
    pj = {"group": ["exchange", "inst_id"], "order": ["trade_id"], "price": "price", "threshold": 0.05}
    assert run_one(client, "price_jump", "trades", pj, scope) == (n, n - 1, n - 1)
