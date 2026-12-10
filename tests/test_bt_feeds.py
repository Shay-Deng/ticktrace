"""行情来源：原始层排序与解析、A 股日线读取（design §5.1、§8.1）。"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from ticktrace.backtest.events import BarEvent, BookEvent, TradeEvent
from ticktrace.backtest.feeds import ClickHouseFeed, DailyBarFeed, RawFeed, bar_ts_ns, display_path
from ticktrace.core import SCALE, Side

FIXTURES = Path(__file__).parent / "fixtures"


def trade_msg(tid: int, px: str = "100.5", inst: str = "BTC-USDT") -> str:
    d = {"instId": inst, "tradeId": str(tid), "px": px, "sz": "0.1", "side": "buy", "ts": "1700000000000"}
    return json.dumps({"arg": {"channel": "trades-all", "instId": inst}, "data": [d]})


def book5_msg() -> str:
    d = {"asks": [["101", "1", "0", "1"]], "bids": [["100", "1", "0", "1"]], "ts": "1", "seqId": 5}
    return json.dumps({"arg": {"channel": "books5", "instId": "BTC-USDT"}, "data": [d]})


def snap_msg(inst: str = "BTC-USDT") -> str:
    d = {
        "asks": [["101", "1", "0", "1"]],
        "bids": [["100", "1", "0", "1"]],
        "ts": "1",
        "seqId": 5,
        "prevSeqId": -1,
    }
    return json.dumps({"arg": {"channel": "books", "instId": inst}, "action": "snapshot", "data": [d]})


def write_raw(path: Path, rows: list[tuple[int, str, str]]) -> None:
    with gzip.open(path, "wb") as fh:
        for r, c, m in rows:
            fh.write(json.dumps({"r": r, "c": c, "m": m}).encode() + b"\n")


def test_raw_feed_sorts_by_recv_conn_offset(tmp_path: Path) -> None:
    a, b = tmp_path / "a.jsonl.gz", tmp_path / "b.jsonl.gz"
    # 文件内顺序被打乱；同一 recv_ns 按连接名、再按偏移排序
    write_raw(
        a,
        [
            (30, "c2", trade_msg(5)),
            (10, "c2", trade_msg(2)),
            (10, "c1", trade_msg(1)),
            (10, "c2", trade_msg(3)),
        ],
    )
    write_raw(b, [(20, "c0", trade_msg(4)), (10, "c3", trade_msg(9))])
    feed = RawFeed([a, b], root=tmp_path)
    ids = [ev.trade.trade_id for ev in feed if isinstance(ev, TradeEvent)]
    assert ids == [1, 2, 3, 9, 4, 5]
    d = feed.describe()
    assert [f["path"] for f in d["files"]] == ["a.jsonl.gz", "b.jsonl.gz"]
    assert d["trades"] == 6
    assert d["first_ts_ns"] == 10
    assert d["last_ts_ns"] == 30


def test_raw_feed_lineage_offsets_and_filters(tmp_path: Path) -> None:
    p = tmp_path / "x.jsonl.gz"
    rows = [
        (1, "c", '{"event":"subscribe","arg":{"channel":"books","instId":"BTC-USDT"},"connId":"a"}'),
        (2, "c", "pong"),
        (3, "c", book5_msg()),
        (4, "c", snap_msg()),
        (5, "c", snap_msg("ETH-USDT")),
        (6, "c", trade_msg(7, inst="ETH-USDT")),
        (7, "c", trade_msg(8)),
    ]
    write_raw(p, rows)
    feed = RawFeed([p], insts=["BTC-USDT"])
    events = list(feed)
    assert [type(e) for e in events] == [BookEvent, TradeEvent]
    book, tr = events
    assert isinstance(book, BookEvent)
    assert isinstance(tr, TradeEvent)
    assert book.ts_ns == 4
    assert book.msg.bids[0].px == 100 * SCALE
    assert tr.trade.side is Side.BUY
    assert tr.trade.px == 1005 * SCALE // 10
    # 偏移是该行在解压后字节流中的起始位置
    with gzip.open(p, "rb") as fh:
        raw = fh.read()
    assert raw[tr.trade.lineage.raw_offset :].startswith(b'{"r": 7')
    assert feed.stats.skipped == {
        "channel:books5": 1,
        "control:pong": 1,
        "control:subscribe": 1,
        "inst": 2,
    }
    # 不经过频道预筛时，books5 也会在解析后被过滤
    only_trades = RawFeed([p], channels=["trades-all"])
    assert [type(e) for e in only_trades] == [TradeEvent, TradeEvent]


def test_display_path(tmp_path: Path) -> None:
    assert display_path(tmp_path / "a" / "b.gz", tmp_path) == "a/b.gz"
    assert display_path(Path("/elsewhere/b.gz"), tmp_path) == "/elsewhere/b.gz"
    assert display_path(Path("rel/b.gz"), None) == "rel/b.gz"


def test_bar_ts_is_1500_shanghai() -> None:
    # 2024-01-02 15:00 UTC+8 = 2024-01-02 07:00 UTC
    assert bar_ts_ns("2024-01-02") == 1704178800 * 10**9


def test_daily_feed_csv_fixture() -> None:
    feed = DailyBarFeed([FIXTURES / "ashare_daily_sample.csv"], root=FIXTURES)
    bars = [e.bar for e in feed if isinstance(e, BarEvent)]
    assert len(bars) == 2303
    assert [(b.trade_date, b.code) for b in bars] == sorted((b.trade_date, b.code) for b in bars)
    first = bars[0]
    assert (first.code, first.trade_date, first.open, first.volume) == (
        "sh.600000",
        "2023-01-03",
        727 * 10**6,
        25892521,
    )
    suspended = [b for b in bars if b.trade_status == 0]
    assert suspended
    assert all(b.volume == 0 and b.amount == 0 for b in suspended)
    assert any(b.is_st for b in bars)
    d = feed.describe()
    assert d["bars"] == 2303
    assert d["files"][0]["path"] == "ashare_daily_sample.csv"


def test_daily_feed_jsonl_and_code_filter(tmp_path: Path) -> None:
    p = tmp_path / "bars.jsonl"
    rows = [
        {"date": "2024-01-03", "code": "sh.600000", "open": "7.1", "high": "7.2", "low": "7", "close": "7.1",
         "preclose": "7", "volume": "100", "amount": "710", "tradestatus": "1", "isST": "0"},
        {"date": "2024-01-02", "code": "sh.600000", "open": "7", "high": "7", "low": "7", "close": "7",
         "preclose": "7", "volume": "100", "amount": "700", "tradestatus": "1", "isST": "1"},
        {"date": "2024-01-02", "code": "sz.000001", "open": "9", "high": "9", "low": "9", "close": "9",
         "preclose": "9", "volume": "100", "amount": "900", "tradestatus": "1", "isST": "0"},
    ]  # fmt: skip
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n", encoding="utf-8")
    feed = DailyBarFeed([p], codes=["sh.600000"])
    bars = [e.bar for e in feed if isinstance(e, BarEvent)]
    assert [b.trade_date for b in bars] == ["2024-01-02", "2024-01-03"]
    assert bars[0].is_st
    assert not bars[1].is_st
    assert feed.stats.skipped == {"code": 1}


def test_clickhouse_feed_is_interface_only() -> None:
    f = ClickHouseFeed(None, "BTC-USDT", "2024-01-01", "2024-01-02")
    assert f.describe()["kind"] == "clickhouse"
    with pytest.raises(NotImplementedError):
        iter(f)
