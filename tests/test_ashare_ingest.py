"""A 股入库：原始层记录、批次切分、结构检查、增量判断（design §6.5、§5.4、§7.1）。"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from tests.fake_ch import FakeClient
from tests.test_ashare_fetch import FakeApi, FakeResult
from ticktrace.ashare.fetch import FLAG_HFQ, FLAG_QFQ, FLAG_RAW, K_FIELDS, BaostockFetcher, Response
from ticktrace.ashare.ingest import (
    DAILY_COLUMNS,
    GROUP_FACTOR,
    GROUP_K,
    StockPool,
    batch_id_for,
    ingest,
    iter_batches,
    load_pool,
    load_segment,
    parse_daily_batch,
    parse_factor_batch,
    reload_segments,
    response_records,
    snapshot_version,
)
from ticktrace.ashare.rawlog import SegmentWriter
from ticktrace.core import Source, row_version

T0 = 1_796_925_412_887_039_000
FACTOR_FIELDS = ["code", "dividOperateDate", "foreAdjustFactor", "backAdjustFactor", "adjustFactor"]


def k_row(day: str, code: str, close: str = "8.2800", **over: str) -> list[str]:
    row = {
        "date": day,
        "code": code,
        "open": "8.2000",
        "high": "8.3000",
        "low": "8.1000",
        "close": close,
        "preclose": "8.2000",
        "volume": "1000",
        "amount": "8280.5000",
        "adjustflag": "3",
        "tradestatus": "1",
        "isST": "0",
    }
    row.update(over)
    return [row[f] for f in K_FIELDS.split(",")]


def k_resp(code: str, flag: str, rows: list[list[str]], fields: str = K_FIELDS) -> Response:
    q = {"api": "query_history_k_data_plus", "code": code, "fields": fields, "adjustflag": flag}
    return Response(q, tuple(fields.split(",")), tuple(tuple(r) for r in rows), T0)


def factor_resp(code: str, rows: list[list[str]]) -> Response:
    q = {"api": "query_adjust_factor", "code": code}
    return Response(q, tuple(FACTOR_FIELDS), tuple(tuple(r) for r in rows), T0)


def write_segment(root: Path, group: str, responses: list[Response]) -> str:
    w = SegmentWriter(root, group, T0)
    for resp in responses:
        for rec in response_records(resp):
            w.append(rec)
    seg = w.seal()
    assert seg is not None
    return seg.raw_file


def test_snapshot_version_prefers_latest() -> None:
    assert snapshot_version(T0 + 1_000_000) > snapshot_version(T0)
    # 与 core.row_version 方向相反：那里同来源保留最早收到的
    assert row_version(Source.BAOSTOCK, T0 + 1_000_000) < row_version(Source.BAOSTOCK, T0)
    with pytest.raises(ValueError, match="超出范围"):
        snapshot_version(-1)


def test_batch_id_deterministic() -> None:
    assert batch_id_for("a", 0, 10) == batch_id_for("a", 0, 10)
    assert batch_id_for("a", 0, 10) != batch_id_for("a", 0, 11)
    assert len(batch_id_for("a", 0, 10)) == 16


def test_load_pool(tmp_path: Path) -> None:
    pool = load_pool(Path("config/ashare.yaml"))
    assert len(pool.codes) == 10
    assert pool.start_date == date(2020, 1, 1)
    bad = tmp_path / "p.yaml"
    bad.write_text("start_date: '2020-01-01'\ncodes: [sh.600000, sh.600000]\n")
    with pytest.raises(ValueError, match="重复"):
        load_pool(bad)


def test_response_records_keep_field_names() -> None:
    recs = list(response_records(k_resp("sh.600000", FLAG_RAW, [k_row("2024-06-03", "sh.600000")])))
    assert len(recs) == 1
    obj = json.loads(recs[0].text)
    assert obj["close"] == "8.2800"
    assert recs[0].conn_id == "baostock:query_history_k_data_plus"
    assert recs[0].query is not None
    assert recs[0].query["adjustflag"] == "3"


def test_daily_batch_struct_checks_exact_counts(tmp_path: Path) -> None:
    code = "sh.600000"
    raw = [
        k_row("2024-06-03", code),
        k_row("2024-06-04", code, close=""),
        k_row("2024-06-05", code, close="8.123456789"),
        k_row("2024-06-06", code, volume=""),
        k_row("2024-06-07", code),
    ]
    qfq = [k_row(r[0], code, close="7.4021212800") for r in raw]
    hfq = [k_row(r[0], code, close="98.94422808001") for r in raw]
    raw_file = write_segment(
        tmp_path,
        GROUP_K,
        [k_resp(code, FLAG_RAW, raw), k_resp(code, FLAG_QFQ, qfq), k_resp(code, FLAG_HFQ, hfq)],
    )
    batches = list(iter_batches(tmp_path, raw_file))
    assert len(batches) == 1
    parsed = parse_daily_batch(batches[0])
    assert parsed.checked == 5
    # 注入：2 个空值、1 个价格超过 8 位小数；厂商后复权价 11 位小数让所有行都超精度
    assert (
        parsed.failed("null_value"),
        parsed.failed("precision_loss"),
        parsed.failed("missing_column"),
    ) == (
        2,
        3,
        0,
    )
    assert parsed.rows == []


def test_daily_batch_good_rows_and_lineage(tmp_path: Path) -> None:
    code = "sh.600000"
    raw = [k_row("2024-06-03", code), k_row("2024-06-04", code)]
    qfq = [k_row("2024-06-03", code, close="7.4021212800")]
    raw_file = write_segment(tmp_path, GROUP_K, [k_resp(code, FLAG_RAW, raw), k_resp(code, FLAG_QFQ, qfq)])
    (batch,) = iter_batches(tmp_path, raw_file)
    parsed = parse_daily_batch(batch)
    assert parsed.bad == []
    assert len(parsed.rows) == 2
    row = dict(zip(DAILY_COLUMNS, parsed.rows[0], strict=True))
    assert row["close"] == Decimal("8.28")
    assert row["vendor_qfq_close"] == Decimal("7.4021212800")
    assert row["vendor_hfq_close"] is None
    assert row["raw_file"] == raw_file
    assert row["raw_offset"] == batch.records[0][0]
    assert row["batch_id"] == batch.batch_id
    assert row["ver"] == snapshot_version(T0)


def test_missing_column_detected(tmp_path: Path) -> None:
    code = "sh.600001"
    fields = K_FIELDS.replace(",isST", "")
    rows = [k_row("2024-06-03", code)[:-1], k_row("2024-06-04", code)[:-1]]
    raw_file = write_segment(tmp_path, GROUP_K, [k_resp(code, FLAG_RAW, rows, fields)])
    (batch,) = iter_batches(tmp_path, raw_file)
    assert parse_daily_batch(batch).failed("missing_column") == 2


def test_factor_batch_and_batches_split_by_code(tmp_path: Path) -> None:
    raw_file = write_segment(
        tmp_path,
        GROUP_FACTOR,
        [
            factor_resp("sh.600000", [["sh.600000", "2024-07-15", "1.000000", "11.949786", "11.949786"]]),
            factor_resp(
                "sh.600001",
                [["sh.600001", "2024-07-15", "", "1.0", "1.0"], ["sh.600001", "x", "1", "1", "1"]],
            ),
        ],
    )
    b1, b2 = iter_batches(tmp_path, raw_file)
    assert (b1.code, b2.code) == ("sh.600000", "sh.600001")
    assert b1.offset_to == b2.offset_from
    p1 = parse_factor_batch(b1)
    assert p1.rows[0][1] == date(2024, 7, 15)
    assert p1.rows[0][3] == Decimal("11.949786")
    p2 = parse_factor_batch(b2)
    # 注入：一个空因子、一个非法日期，都按 null_value 隔离，不让整批失败
    assert (p2.checked, p2.failed("null_value"), len(p2.rows)) == (2, 2, 0)


def _client(stored_max: date | None, stored: list[tuple[Any, ...]], committed: bool = False) -> FakeClient:
    return FakeClient(
        [
            ("FROM ingest_batches", [(1 if committed else 0,)]),
            (
                "max(trade_date) FROM ashare_daily",
                [(0, date(1970, 1, 1)) if stored_max is None else (5, stored_max)],
            ),
            ("FROM ashare_adj_factor FINAL", stored),
        ]
    )


FACTORS = [["sh.600000", "2024-07-15", "1.000000", "11.949786", "11.949786"]]
STORED = [(date(2024, 7, 15), Decimal("1.00000000"), Decimal("11.94978600"), Decimal("11.94978600"))]


def _fetcher(results: list[Any]) -> BaostockFetcher:
    return BaostockFetcher(FakeApi(results), backoff_s=0.0, sleep=lambda _: None, clock_ns=lambda: T0)


def _k(rows: list[list[str]]) -> FakeResult:
    return FakeResult(rows, K_FIELDS.split(","))


def test_ingest_full_then_incremental_then_up_to_date(tmp_path: Path) -> None:
    pool = StockPool(date(2024, 6, 1), ("sh.600000",))
    rows = [k_row("2024-06-03", "sh.600000"), k_row("2024-06-04", "sh.600000")]
    results: list[Any] = [FakeResult(FACTORS, FACTOR_FIELDS), _k(rows), _k(rows), _k(rows)]
    client = _client(None, [])
    rep = ingest(client, _fetcher(results), pool, tmp_path, date(2024, 6, 4), clock_ns=lambda: T0)
    assert rep.full_fetch == ["sh.600000"]
    assert (rep.daily.inserted, rep.factor.inserted, rep.daily.quarantined) == (2, 1, 0)
    assert len(client.inserts["ashare_daily"]) == 2
    assert len(client.inserts["ingest_batches"]) == 2
    # 每个批次 3 条结构检查结果
    assert len(client.inserts["dq_results"]) == 6
    assert len(rep.segments) == 2

    # 已入库到 06-04、因子未变：从 06-05 起增量拉取，因子不重复写入
    client2 = _client(date(2024, 6, 4), STORED)
    new = [k_row("2024-06-05", "sh.600000")]
    rep2 = ingest(
        client2,
        _fetcher([FakeResult(FACTORS, FACTOR_FIELDS), _k(new), _k(new), _k(new)]),
        pool,
        tmp_path,
        date(2024, 6, 5),
        clock_ns=lambda: T0 + 10**9,
    )
    assert rep2.incremental == ["sh.600000"]
    assert (rep2.daily.inserted, rep2.factor.inserted, rep2.factor.unchanged) == (1, 0, 1)

    # 已是最新：只拉因子，不拉日线
    client3 = _client(date(2024, 6, 5), STORED)
    rep3 = ingest(
        client3,
        _fetcher([FakeResult(FACTORS, FACTOR_FIELDS)]),
        pool,
        tmp_path,
        date(2024, 6, 5),
        clock_ns=lambda: T0 + 2 * 10**9,
    )
    assert rep3.up_to_date == ["sh.600000"]
    assert rep3.daily.batches == 0


def test_ingest_refetches_history_when_factors_change(tmp_path: Path) -> None:
    pool = StockPool(date(2024, 6, 1), ("sh.600000",))
    changed = [*FACTORS, ["sh.600000", "2025-07-15", "1.000000", "12.5", "12.5"]]
    rows = [k_row("2024-06-03", "sh.600000")]
    client = _client(date(2024, 6, 4), STORED)
    rep = ingest(
        client,
        _fetcher([FakeResult(changed, FACTOR_FIELDS), _k(rows), _k(rows), _k(rows)]),
        pool,
        tmp_path,
        date(2025, 7, 20),
        clock_ns=lambda: T0,
    )
    assert rep.full_fetch == ["sh.600000"]
    k_call = [c for c in client.queries if "ashare_daily" in c]
    assert k_call


def test_ingest_failure_isolated_and_raw_sealed(tmp_path: Path) -> None:
    pool = StockPool(date(2024, 6, 1), ("sh.600000", "sh.600001"))
    rows = [k_row("2024-06-03", "sh.600001")]
    fails: list[Any] = [OSError("x"), OSError("x"), OSError("x")]
    ok: list[Any] = [FakeResult(FACTORS, FACTOR_FIELDS), _k(rows), _k(rows), _k(rows)]
    client = _client(None, [])
    rep = ingest(client, _fetcher(fails + ok), pool, tmp_path, date(2024, 6, 4), clock_ns=lambda: T0)
    assert rep.failed == ["sh.600000"]
    assert (rep.failures, rep.retries) == (1, 2)
    assert rep.daily.inserted == 1


def test_committed_batches_skipped(tmp_path: Path) -> None:
    raw_file = write_segment(
        tmp_path, GROUP_K, [k_resp("sh.600000", FLAG_RAW, [k_row("2024-06-03", "sh.600000")])]
    )
    client = _client(None, [], committed=True)
    stats = load_segment(client, tmp_path, raw_file, "ashare_daily", datetime(2024, 1, 1, tzinfo=UTC))
    assert (stats.batches, stats.skipped, stats.inserted) == (1, 1, 0)
    out = reload_segments(client, tmp_path, [raw_file])
    assert out[raw_file].skipped == 1
    assert "ashare_daily" not in client.inserts


def test_suspended_day_empty_volume_is_zero(tmp_path: Path) -> None:
    code = "sh.600900"
    raw = [
        # 停牌日：baostock 给空成交量、成交额，按 0 处理
        k_row("2021-11-29", code, volume="", amount="", tradestatus="0"),
        # 交易日的空成交量仍然是空值问题
        k_row("2021-11-30", code, volume=""),
    ]
    raw_file = write_segment(tmp_path, GROUP_K, [k_resp(code, FLAG_RAW, raw)])
    (batch,) = iter_batches(tmp_path, raw_file)
    parsed = parse_daily_batch(batch)
    assert (len(parsed.rows), parsed.failed("null_value")) == (1, 1)
    row = dict(zip(DAILY_COLUMNS, parsed.rows[0], strict=True))
    assert (row["volume"], row["amount"], row["trade_status"]) == (0, Decimal(0), 0)
