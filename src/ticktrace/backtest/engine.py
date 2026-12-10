"""事件循环（design §8.1，保证 G5）。

- 最小堆，按 ``(ts_ns, kind_priority, seq)`` 排序，``seq`` 全局自增。
- 行情事件由 Feed 逐个拉取：堆里最多同时放一个尚未处理的行情事件，处理它时再拉下一个。
  这与“把全部行情预先放进堆里”的顺序完全相同，但内存只和挂起的内部事件数量有关。
- 时间只来自事件：``now`` 是当前事件的时间。本模块不读取系统时钟、不使用随机数。
- 订单延迟：提交时刻 ``t`` 的下单、撤单在 ``t + order_latency_ns`` 作为 OrderEvent 到达撮合。
- 结束条件：Feed 耗尽后，运行结束时间 ``end_ts`` = 最后一个行情事件的时间；
  堆中晚于 ``end_ts`` 的事件不再处理，按类型计入 ``dropped``（例如策略为未来设的定时器）。
- 净值采样：``equity_interval_ns > 0`` 时在每个整数倍时刻采样（记录该时刻之前全部事件处理完后的状态）；
  为 0 时在每个不同的事件时间之后采样（A 股日线：每个交易日一行）。最后再记录一行结束状态。
"""

from __future__ import annotations

import heapq
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from ticktrace.backtest.account import Account
from ticktrace.backtest.events import (
    BarEvent,
    BookEvent,
    Event,
    FillEvent,
    MarketEvent,
    OrderAction,
    OrderEvent,
    OrderUpdateEvent,
    Priority,
    TimerEvent,
    TradeEvent,
)
from ticktrace.backtest.feeds import Feed
from ticktrace.backtest.orders import Fill, Order, OrderType, OrderUpdate, TimeInForce
from ticktrace.backtest.strategy import Context, Strategy
from ticktrace.book.l2 import OrderBook
from ticktrace.core import Side


class Venue(Protocol):
    """撮合场所：加密货币 ``Matcher`` 或 A 股 ``DailyMatcher``。"""

    def on_market(self, ev: MarketEvent, now: int) -> None: ...
    def on_new(self, o: Order, now: int) -> None: ...
    def on_cancel(self, o: Order, now: int) -> None: ...
    def mark_price(self, inst: str) -> int | None: ...
    def drain(self) -> list[Fill | OrderUpdate]: ...


@dataclass(frozen=True, slots=True)
class EngineConfig:
    order_latency_ns: int = 0
    equity_interval_ns: int = 0

    def __post_init__(self) -> None:
        if self.order_latency_ns < 0 or self.equity_interval_ns < 0:
            raise ValueError("order_latency_ns 与 equity_interval_ns 不能为负")


@dataclass(frozen=True, slots=True)
class EquityRow:
    ts_ns: int
    cash: int
    value: int
    equity: int
    # 持仓按标的排序后的 (标的, 数量)
    positions: tuple[tuple[str, int], ...]


@dataclass(slots=True)
class RunStats:
    events: dict[str, int] = field(default_factory=dict)
    dropped: dict[str, int] = field(default_factory=dict)
    start_ts: int | None = None
    end_ts: int | None = None

    @property
    def total(self) -> int:
        return sum(self.events.values())


EventSink = Callable[[int, Event, Order | None], None]


class Engine:
    def __init__(
        self,
        feed: Feed,
        venue: Venue,
        account: Account,
        strategy: Strategy,
        cfg: EngineConfig | None = None,
        sink: EventSink | None = None,
    ) -> None:
        self.feed = feed
        self.venue = venue
        self.account = account
        self.strategy = strategy
        self.cfg = cfg or EngineConfig()
        self.sink = sink
        self.ctx = Context(self)
        self.now = -1
        self.orders: dict[int, Order] = {}
        self.fills: list[Fill] = []
        self.equity: list[EquityRow] = []
        self.stats = RunStats()
        self._heap: list[tuple[int, int, int, Event]] = []
        self._seq = 0
        self._next_order_id = 1
        self._feed_it: Iterator[MarketEvent] | None = None
        self._feed_done = False
        self._last_feed_ts: int | None = None
        self._next_sample: int | None = None
        self._last_ts: int | None = None

    # ---- 调度 ----

    def _push(self, ev: Event) -> None:
        if ev.ts_ns < self.now:
            raise ValueError(f"事件时间早于当前时间: {ev.ts_ns} < {self.now}")
        heapq.heappush(self._heap, (ev.ts_ns, int(ev.priority), self._seq, ev))
        self._seq += 1

    def _pull_feed(self) -> None:
        assert self._feed_it is not None
        try:
            ev = next(self._feed_it)
        except StopIteration:
            self._feed_done = True
            self.stats.end_ts = self._last_feed_ts
            return
        if self._last_feed_ts is not None and ev.ts_ns < self._last_feed_ts:
            raise ValueError(f"Feed 时间倒退: {ev.ts_ns} < {self._last_feed_ts}")
        self._last_feed_ts = ev.ts_ns
        self._push(ev)

    def run(self) -> RunStats:
        self._feed_it = iter(self.feed)
        self._pull_feed()
        started = False
        while self._heap:
            ts, prio, seq, ev = heapq.heappop(self._heap)
            if self._feed_done and self.stats.end_ts is not None and ts > self.stats.end_ts:
                self.stats.dropped[ev.kind] = self.stats.dropped.get(ev.kind, 0) + 1
                continue
            self._sample_before(ts)
            self.now = ts
            if not started:
                started = True
                self.stats.start_ts = ts
                self.strategy.on_start(self.ctx)
            if prio == Priority.MARKET:
                self._pull_feed()
            order = self._dispatch(ev)
            self.stats.events[ev.kind] = self.stats.events.get(ev.kind, 0) + 1
            if self.sink is not None:
                self.sink(seq, ev, order)
        if started:
            self.strategy.on_end(self.ctx)
            self._record_equity(self.now)
        return self.stats

    def _dispatch(self, ev: Event) -> Order | None:
        now = self.now
        if isinstance(ev, TradeEvent):
            self.venue.on_market(ev, now)
            self._drain()
            self.strategy.on_trade(self.ctx, ev.trade)
        elif isinstance(ev, BookEvent):
            self.venue.on_market(ev, now)
            self._drain()
            self.strategy.on_book(self.ctx, ev.msg)
        elif isinstance(ev, BarEvent):
            self.venue.on_market(ev, now)
            self._drain()
            self.strategy.on_bar(self.ctx, ev.bar)
        elif isinstance(ev, OrderEvent):
            if ev.action is OrderAction.NEW:
                self.venue.on_new(ev.order, now)
            else:
                self.venue.on_cancel(ev.order, now)
            self._drain()
            return ev.order
        elif isinstance(ev, FillEvent):
            self.strategy.on_fill(self.ctx, ev.fill)
        elif isinstance(ev, OrderUpdateEvent):
            self.strategy.on_order_update(self.ctx, ev.update)
        else:
            self.strategy.on_timer(self.ctx, ev.tag)
        return None

    def _drain(self) -> None:
        for notice in self.venue.drain():
            if isinstance(notice, Fill):
                self.fills.append(notice)
                self._push(FillEvent(self.now, notice))
            else:
                self._push(OrderUpdateEvent(self.now, notice))

    # ---- 净值 ----

    def _sample_before(self, ts: int) -> None:
        interval = self.cfg.equity_interval_ns
        if interval:
            if self._next_sample is None:
                self._next_sample = (ts // interval + 1) * interval
            while self._next_sample <= ts:
                self._record_equity(self._next_sample)
                self._next_sample += interval
        elif self._last_ts is not None and ts > self._last_ts:
            self._record_equity(self._last_ts)
        self._last_ts = ts

    def _record_equity(self, ts: int) -> None:
        marks: dict[str, int] = {}
        for inst in self.account.positions:
            px = self.venue.mark_price(inst)
            if px is not None:
                marks[inst] = px
        value, equity = self.account.equity(marks)
        positions = tuple(sorted((i, q) for i, q in self.account.positions.items()))
        self.equity.append(EquityRow(ts, self.account.cash, value, equity, positions))

    # ---- 策略接口的实现 ----

    def submit(
        self,
        inst: str,
        side: Side,
        qty: int,
        px: int | None,
        order_type: OrderType,
        tif: TimeInForce,
        tag: str,
    ) -> int:
        oid = self._next_order_id
        self._next_order_id += 1
        order = Order(oid, inst, side, qty, px, order_type, tif, self.now, tag=tag)
        self.orders[oid] = order
        self._push(OrderEvent(self.now + self.cfg.order_latency_ns, OrderAction.NEW, order))
        return oid

    def cancel(self, order_id: int) -> bool:
        order = self.orders.get(order_id)
        if order is None or order.is_done:
            return False
        self._push(OrderEvent(self.now + self.cfg.order_latency_ns, OrderAction.CANCEL, order))
        return True

    def set_timer(self, ts_ns: int, tag: str = "") -> None:
        self._push(TimerEvent(ts_ns, tag))

    def book(self, inst: str) -> OrderBook:
        getter: Any = getattr(self.venue, "book", None)
        if getter is None:
            raise TypeError("当前撮合场所没有订单簿")
        book: OrderBook = getter(inst)
        return book
