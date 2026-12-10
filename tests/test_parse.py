"""OKX 报文解析（design §2.1、§2.2）。样例来自 M0 实测报文。"""

from __future__ import annotations

import pytest

from ticktrace.core import BookAction, Lineage, Side, Source
from ticktrace.sources.okx.parse import (
    Control,
    parse_archive_row,
    parse_rest_book,
    parse_rest_trades,
    parse_ws,
)

TRADE = (
    '{"arg":{"channel":"trades-all","instId":"BTC-USDT"},"data":[{"instId":"BTC-USDT",'
    '"tradeId":"1105118887","px":"47699.7","sz":"0.0006671","side":"buy","source":"0","ts":"1796923416621"}]}'
)
BOOK = (
    '{"arg":{"channel":"books","instId":"BTC-USDT"},"action":"update","data":[{"asks":[["47699.8","0.5","0","3"]],'
    '"bids":[["47699.7","0","0","0"]],"ts":"1796923416700","checksum":0,"seqId":11,"prevSeqId":10}]}'
)
BOOKS5 = (
    '{"arg":{"channel":"books5","instId":"BTC-USDT"},"data":[{"asks":[["2","1","0","1"]],'
    '"bids":[["1","1","0","1"]],"instId":"BTC-USDT","ts":"1","seqId":5}]}'
)


def test_trades_all(lineage: Lineage) -> None:
    out = parse_ws(TRADE, 123, lineage)
    assert isinstance(out, list)
    (t,) = out
    assert (t.trade_id, t.px, t.sz, t.side, t.exch_ts_ms, t.recv_ns) == (
        1105118887,
        4_769_970_000_000,
        66_710,
        Side.BUY,
        1796923416621,
        123,
    )


def test_books_update(lineage: Lineage) -> None:
    m = parse_ws(BOOK, 1, lineage)
    assert not isinstance(m, (list, Control))
    assert m.action is BookAction.UPDATE
    assert (m.seq_id, m.prev_seq_id) == (11, 10)
    assert m.bids[0].sz == 0
    assert m.asks[0].orders == 3


def test_books5_is_snapshot_without_prev(lineage: Lineage) -> None:
    m = parse_ws(BOOKS5, 1, lineage)
    assert not isinstance(m, (list, Control))
    assert m.channel == "books5"
    assert m.action is BookAction.SNAPSHOT
    assert m.prev_seq_id == -1


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("pong", "pong"),
        ('{"event":"subscribe","arg":{"channel":"books"}}', "subscribe"),
        ('{"event":"notice","msg":"x","code":"64010"}', "notice"),
        ('{"arg":{"channel":"tickers","instId":"X"},"data":[]}', "unknown_channel"),
    ],
)
def test_control(text: str, kind: str, lineage: Lineage) -> None:
    out = parse_ws(text, 1, lineage)
    assert isinstance(out, Control)
    assert out.kind == kind


def test_rest_trades(lineage: Lineage) -> None:
    body = (
        '{"code":"0","msg":"","data":[{"instId":"BTC-USDT","side":"sell","sz":"0.00001",'
        '"source":"0","px":"29963.2","tradeId":"242720720","ts":"1654161646974"}]}'
    )
    (t,) = parse_rest_trades(body, 9, lineage)
    assert t.side is Side.SELL
    assert t.sz == 1000
    with pytest.raises(ValueError, match="REST"):
        parse_rest_trades('{"code":"50011","msg":"too many","data":[]}', 9, lineage)


def test_rest_book(lineage: Lineage) -> None:
    body = '{"code":"0","msg":"","data":[{"asks":[["2","1","0","1"]],"bids":[],"ts":"5","seqId":42}]}'
    m = parse_rest_book(body, "BTC-USDT", 1, lineage)
    assert (m.seq_id, m.inst_id, len(m.asks)) == (42, "BTC-USDT", 1)
    with pytest.raises(ValueError, match="REST"):
        parse_rest_book('{"code":"1","msg":"e"}', "BTC-USDT", 1, lineage)


def test_archive_row_scientific_notation() -> None:
    lin = Lineage(Source.ARCHIVE, "f.zip", "f.zip", 100, "b")
    row = ["BTC-USDT", "1102735055", "sell", "47615.9", "1.1e-05", "1796659200113", "0"]
    t, notes = parse_archive_row(row, 7, lin)
    assert (t.trade_id, t.sz, t.side) == (1102735055, 1100, Side.SELL)
    assert notes == []


def test_archive_row_float_artifact_normalized() -> None:
    lin = Lineage(Source.ARCHIVE, "f.zip", "f.zip", 0, "b")
    # M0 实测归档中的真实样例：真实数量为 0.00215953
    row = ["BTC-USDT", "1102753027", "sell", "47861.4", "0.0021595299999999998", "1796660149048", "0"]
    t, notes = parse_archive_row(row, 7, lin)
    assert t.sz == 215_953
    assert notes == ["size 0.0021595299999999998 -> 0.00215953"]
