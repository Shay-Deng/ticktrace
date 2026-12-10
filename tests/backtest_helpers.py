"""回测测试的公共构造函数。价格、数量直接用小整数（定点单位），便于手算。"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ticktrace.backtest.account import Account
from ticktrace.backtest.events import BookEvent, MarketEvent, TradeEvent
from ticktrace.backtest.matcher import CryptoMatcherConfig, Matcher
from ticktrace.backtest.orders import Order, OrderType, TimeInForce
from ticktrace.core import BookAction, BookMsg, DailyBar, Level, Lineage, Side, Source, Trade

LIN = Lineage(Source.WS, "c", "f", 0)
INST = "X"


def book_msg(
    seq: int,
    prev: int,
    bids: list[tuple[int, int]] | None = None,
    asks: list[tuple[int, int]] | None = None,
    action: BookAction = BookAction.UPDATE,
    inst: str = INST,
) -> BookMsg:
    return BookMsg(
        exchange="okx",
        inst_id=inst,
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


def snapshot(
    bids: list[tuple[int, int]], asks: list[tuple[int, int]], seq: int = 1, inst: str = INST
) -> BookMsg:
    return book_msg(seq, -1, bids, asks, BookAction.SNAPSHOT, inst)


def trade(px: int, sz: int, side: Side, tid: int = 1, inst: str = INST) -> Trade:
    return Trade("okx", inst, tid, px, sz, side, tid, tid, LIN)


def order(
    oid: int,
    side: Side,
    qty: int,
    px: int | None,
    tif: TimeInForce = TimeInForce.GTC,
    inst: str = INST,
    order_type: OrderType | None = None,
) -> Order:
    if order_type is None:
        order_type = OrderType.LIMIT if px is not None else OrderType.MARKET
    return Order(oid, inst, side, qty, px, order_type, tif, 0)


class BookSim:
    """一个撮合器加一个顺序递增的 seqId，方便连续推送增量。"""

    def __init__(
        self,
        cash: int = 10**12,
        pos: int = 1000,
        cfg: CryptoMatcherConfig | None = None,
        bids: list[tuple[int, int]] | None = None,
        asks: list[tuple[int, int]] | None = None,
    ) -> None:
        self.account = Account.open(cash, {INST: pos})
        self.m = Matcher([INST], self.account, cfg or CryptoMatcherConfig())
        self.seq = 1
        self.now = 0
        b = bids if bids is not None else [(100, 5), (99, 3)]
        a = asks if asks is not None else [(101, 2), (102, 7)]
        self.m.on_market(BookEvent(0, snapshot(b, a)), 0)

    def tick(self) -> int:
        self.now += 1
        return self.now

    def update(
        self, bids: list[tuple[int, int]] | None = None, asks: list[tuple[int, int]] | None = None
    ) -> None:
        msg = book_msg(self.seq + 1, self.seq, bids, asks)
        self.seq += 1
        self.m.on_market(BookEvent(self.tick(), msg), self.now)

    def trade(self, px: int, sz: int, side: Side) -> None:
        self.m.on_market(TradeEvent(self.tick(), trade(px, sz, side)), self.now)

    def new(self, o: Order) -> Order:
        self.m.on_new(o, self.tick())
        return o


class ListFeed:
    """按给定顺序产出事件的 Feed（测试用）。"""

    def __init__(self, events: list[MarketEvent]) -> None:
        self.events = events

    def __iter__(self) -> Iterator[MarketEvent]:
        return iter(self.events)

    def describe(self) -> dict[str, Any]:
        return {"kind": "list", "n": len(self.events)}


def bar(
    code: str,
    date: str,
    open_: int,
    close: int | None = None,
    preclose: int | None = None,
    volume: int = 10**6,
    status: int = 1,
    is_st: bool = False,
) -> DailyBar:
    c = close if close is not None else open_
    return DailyBar(
        code=code,
        trade_date=date,
        open=open_,
        high=max(open_, c),
        low=min(open_, c),
        close=c,
        preclose=preclose if preclose is not None else open_,
        volume=volume,
        amount=0,
        trade_status=status,
        is_st=is_st,
        lineage=Lineage(Source.BAOSTOCK, "file", "f", 0),
    )
