"""L2 订单簿重建与检查（design §6.3，保证 G3）。"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from ticktrace.book.l2 import BookStatus, OrderBook
from ticktrace.core import BookAction, BookMsg, Level, Lineage, Source

LIN = Lineage(Source.WS, "c", "f", 0)


def msg(
    action: BookAction,
    seq: int,
    prev: int,
    bids: list[tuple[int, int]] | None = None,
    asks: list[tuple[int, int]] | None = None,
) -> BookMsg:
    return BookMsg(
        exchange="okx",
        inst_id="BTC-USDT",
        channel="books",
        action=action,
        seq_id=seq,
        prev_seq_id=prev,
        exch_ts_ms=seq,
        recv_ns=seq,
        bids=tuple(Level(p, s, 1) for p, s in bids or []),
        asks=tuple(Level(p, s, 1) for p, s in asks or []),
        lineage=LIN,
    )


SNAP = BookAction.SNAPSHOT
UPD = BookAction.UPDATE


def snapshot_book() -> OrderBook:
    b = OrderBook("BTC-USDT")
    r = b.apply(msg(SNAP, 10, -1, bids=[(100, 5), (99, 3)], asks=[(101, 2), (102, 7)]))
    assert r.status is BookStatus.OK
    return b


def test_snapshot_and_top() -> None:
    b = snapshot_book()
    assert b.synced
    bids, asks = b.top(5)
    assert [lv.px for lv in bids] == [100, 99]
    assert [lv.px for lv in asks] == [101, 102]
    assert b.top(0) == ((), ())
    assert b.depth() == (2, 2)
    assert b.bid_size(99) == 3
    assert b.ask_size(103) == 0


def test_update_insert_modify_delete() -> None:
    b = snapshot_book()
    r = b.apply(msg(UPD, 15, 10, bids=[(100, 0), (98, 4)], asks=[(101, 9)]))
    assert r.status is BookStatus.OK
    best_bid, best_ask = b.best_bid(), b.best_ask()
    assert best_bid is not None
    assert best_ask is not None
    assert (best_bid.px, best_ask.sz) == (99, 9)
    assert [lv.px for lv in b.bids_from_best()] == [99, 98]
    assert [lv.px for lv in b.asks_from_best()] == [101, 102]
    assert b.seq_id == 15


def test_seq_gap_marks_unsynced() -> None:
    b = snapshot_book()
    r = b.apply(msg(UPD, 20, 16, asks=[(101, 1)]))
    assert r.status is BookStatus.SEQ_GAP
    assert not r.healthy
    assert not b.synced
    # 未同步时后续增量一律拒绝，直到新快照
    assert b.apply(msg(UPD, 21, 20)).status is BookStatus.NOT_SYNCED
    assert b.apply(msg(SNAP, 30, -1, bids=[(1, 1)], asks=[(2, 1)])).status is BookStatus.OK
    assert b.synced


def test_heartbeat_and_reset() -> None:
    b = snapshot_book()
    assert b.apply(msg(UPD, 10, 10)).status is BookStatus.HEARTBEAT
    r = b.apply(msg(UPD, 3, 10, asks=[(103, 1)]))
    assert r.status is BookStatus.SEQ_RESET
    assert r.healthy
    assert b.apply(msg(UPD, 5, 3, asks=[(104, 1)])).status is BookStatus.OK


def test_bad_snapshot_and_crossed() -> None:
    b = OrderBook("X")
    assert b.apply(msg(SNAP, 1, 7)).status is BookStatus.BAD_SNAPSHOT
    b = snapshot_book()
    r = b.apply(msg(UPD, 11, 10, bids=[(101, 1)]))
    assert r.status is BookStatus.CROSSED
    assert not b.synced


def test_delete_missing_counted_not_fatal() -> None:
    b = snapshot_book()
    r = b.apply(msg(UPD, 11, 10, bids=[(50, 0)], asks=[(500, 0)]))
    assert r.status is BookStatus.OK
    assert r.deleted_missing == 2


def test_reset_clears() -> None:
    b = snapshot_book()
    b.reset()
    assert b.best_bid() is None
    assert b.best_ask() is None
    assert b.seq_id == -1


# 性质测试：任意增量序列下，与朴素的字典实现结果一致
level_updates = st.lists(st.tuples(st.integers(1, 40), st.integers(0, 5)), max_size=8)


@settings(max_examples=300)
@given(st.lists(st.tuples(level_updates, level_updates), max_size=30))
def test_matches_naive_reference(steps: list[tuple[list[tuple[int, int]], list[tuple[int, int]]]]) -> None:
    b = OrderBook("X")
    b.apply(msg(SNAP, 0, -1))
    ref_b: dict[int, int] = {}
    ref_a: dict[int, int] = {}
    for seq, (bids, raw_asks) in enumerate(steps):
        # 买盘只用 1..40 的价格，卖盘平移到 41..80，保证不交叉
        asks = [(p + 40, s) for p, s in raw_asks]
        r = b.apply(msg(UPD, seq + 1, seq, bids=bids, asks=asks))
        assert r.healthy
        for book, ups in ((ref_b, bids), (ref_a, asks)):
            for p, s in ups:
                if s == 0:
                    book.pop(p, None)
                else:
                    book[p] = s
        bids_top, asks_top = b.top(100)
        assert [(lv.px, lv.sz) for lv in bids_top] == sorted(ref_b.items(), reverse=True)
        assert [(lv.px, lv.sz) for lv in asks_top] == sorted(ref_a.items())
