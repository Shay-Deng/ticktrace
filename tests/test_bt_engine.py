"""事件循环：排序、延迟、结束条件、净值采样、不读系统时钟（design §8.1，G5）。"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import pytest

from tests.backtest_helpers import INST, ListFeed, bar, book_msg, snapshot, trade
from ticktrace.backtest.account import Account
from ticktrace.backtest.daily import DailyMatcher, DailyMatcherConfig
from ticktrace.backtest.engine import Engine, EngineConfig
from ticktrace.backtest.events import BookEvent, Event, MarketEvent, TradeEvent
from ticktrace.backtest.feeds import RawFeed
from ticktrace.backtest.matcher import CryptoMatcherConfig, Matcher
from ticktrace.backtest.orders import Fill, Order, OrderUpdate, TimeInForce
from ticktrace.backtest.strategies.market_maker import MarketMaker, MarketMakerParams
from ticktrace.backtest.strategy import BaseStrategy, Context
from ticktrace.core import SCALE, BookMsg, DailyBar, Side, Trade

FIXTURES = Path(__file__).parent / "fixtures"


class Recorder(BaseStrategy):
    """记录回调顺序；在指定的行情上下单、设定时器。"""

    def __init__(self) -> None:
        self.log: list[tuple[str, int, str]] = []
        self.submitted: list[int] = []

    def on_start(self, ctx: Context) -> None:
        self.log.append(("start", ctx.now, ""))

    def on_trade(self, ctx: Context, t: Trade) -> None:
        self.log.append(("trade", ctx.now, str(t.trade_id)))
        if t.trade_id == 1:
            self.submitted.append(ctx.submit(INST, Side.BUY, 6, 101, TimeInForce.IOC, "t1"))
            ctx.set_timer(ctx.now, "same-ts")
            ctx.set_timer(ctx.now + 10**9, "far-future")

    def on_book(self, ctx: Context, msg: BookMsg) -> None:
        self.log.append(("book", ctx.now, str(msg.seq_id)))

    def on_fill(self, ctx: Context, f: Fill) -> None:
        self.log.append(("fill", ctx.now, str(f.order_id)))

    def on_order_update(self, ctx: Context, u: OrderUpdate) -> None:
        self.log.append(("update", ctx.now, u.reason))

    def on_timer(self, ctx: Context, tag: str) -> None:
        self.log.append(("timer", ctx.now, tag))

    def on_end(self, ctx: Context) -> None:
        self.log.append(("end", ctx.now, ""))


def crypto_engine(
    events: list[MarketEvent], strategy: BaseStrategy, latency: int = 0, interval: int = 0
) -> Engine:
    acct = Account.open(10**12, {INST: 100})
    m = Matcher([INST], acct, CryptoMatcherConfig())
    return Engine(ListFeed(events), m, acct, strategy, EngineConfig(latency, interval))


def base_events() -> list[MarketEvent]:
    return [
        BookEvent(10, snapshot([(100, 5)], [(101, 5)])),
        TradeEvent(20, trade(100, 1, Side.SELL, tid=1)),
        # 与下单同一时刻的行情先于订单到达处理
        TradeEvent(20, trade(100, 1, Side.SELL, tid=2)),
        BookEvent(30, book_msg(2, 1, bids=[(100, 4)])),
    ]


def test_order_of_processing_same_timestamp() -> None:
    s = Recorder()
    e = crypto_engine(base_events(), s)
    e.run()
    assert s.log == [
        ("start", 10, ""),
        ("book", 10, "1"),
        ("trade", 20, "1"),
        ("trade", 20, "2"),
        ("fill", 20, "1"),
        ("update", 20, "IOC_REMAINDER"),
        ("timer", 20, "same-ts"),
        ("book", 30, "2"),
        ("end", 30, ""),
    ]
    assert e.stats.dropped == {"timer": 1}
    assert e.stats.events == {"book": 2, "trade": 2, "order": 1, "fill": 1, "update": 1, "timer": 1}
    assert (e.stats.start_ts, e.stats.end_ts) == (10, 30)
    assert e.orders[1].arrive_ns == 20


def test_order_latency() -> None:
    s = Recorder()
    e = crypto_engine(base_events(), s, latency=5)
    e.run()
    # 订单在 20 + 5 到达，此时盘口未变，IOC 吃到 101 的 1 个
    assert e.orders[1].arrive_ns == 25
    assert ("fill", 25, "1") in s.log
    assert e.fills[0].ts_ns == 25


def test_sink_receives_every_event_in_order() -> None:
    seen: list[tuple[int, int, str]] = []

    def sink(seq: int, ev: Event, order: Order | None) -> None:
        seen.append((ev.ts_ns, int(ev.priority), ev.kind))

    acct = Account.open(10**12, {INST: 100})
    e = Engine(
        ListFeed(base_events()), Matcher([INST], acct, CryptoMatcherConfig()), acct, Recorder(), sink=sink
    )
    e.run()
    assert seen == sorted(seen, key=lambda x: (x[0], x[1]))
    assert len(seen) == e.stats.total


def test_feed_time_going_backwards_raises() -> None:
    events: list[MarketEvent] = [TradeEvent(20, trade(1, 1, Side.BUY)), TradeEvent(10, trade(1, 1, Side.BUY))]
    with pytest.raises(ValueError, match="倒退"):
        crypto_engine(events, BaseStrategy()).run()


def test_cannot_schedule_into_the_past() -> None:
    class Bad(BaseStrategy):
        def on_trade(self, ctx: Context, t: Trade) -> None:
            ctx.set_timer(ctx.now - 1)

    with pytest.raises(ValueError, match="早于"):
        crypto_engine([TradeEvent(20, trade(1, 1, Side.BUY))], Bad()).run()


def test_cancel_api() -> None:
    class C(BaseStrategy):
        def __init__(self) -> None:
            self.results: list[bool] = []

        def on_book(self, ctx: Context, msg: BookMsg) -> None:
            if msg.seq_id == 1:
                oid = ctx.submit(INST, Side.BUY, 1, 99)
                self.results.append(ctx.cancel(oid))
                assert [o.order_id for o in ctx.open_orders(INST)] == [oid]
            else:
                self.results.append(ctx.cancel(1))
                self.results.append(ctx.cancel(999))
                assert ctx.open_orders() == []
                assert ctx.cash == ctx.available_cash()

    s = C()
    e = crypto_engine([BookEvent(10, snapshot([(100, 5)], [(101, 5)])), BookEvent(20, book_msg(2, 1))], s)
    e.run()
    assert s.results == [True, False, False]
    assert e.orders[1].reason == "USER_CANCEL"


def test_empty_feed() -> None:
    e = crypto_engine([], Recorder())
    stats = e.run()
    assert stats.total == 0
    assert e.equity == []


def test_equity_interval_sampling() -> None:
    events: list[MarketEvent] = [
        BookEvent(1_500, snapshot([(100, 5)], [(102, 5)])),
        TradeEvent(3_200, trade(100, 1, Side.SELL)),
    ]
    e = crypto_engine(events, BaseStrategy(), interval=1_000)
    e.run()
    # 2000、3000 两个整数倍时刻，加上结束时刻 3200
    assert [r.ts_ns for r in e.equity] == [2_000, 3_000, 3_200]
    # 中间价 101 × 持仓 100
    assert e.equity[0].value == 101 * 100
    assert e.equity[0].equity == 10**12 + 101 * 100
    assert e.equity[0].positions == ((INST, 100),)


def test_equity_per_timestamp_for_daily() -> None:
    acct = Account.open(10**20)
    venue = DailyMatcher(acct, DailyMatcherConfig())
    bars: list[DailyBar] = [
        bar("sh.600000", "2024-01-02", 10 * SCALE),
        bar("sz.000001", "2024-01-02", 20 * SCALE),
        bar("sh.600000", "2024-01-03", 11 * SCALE),
    ]
    feed = ListFeed([*(_bar_event(b, i) for i, b in enumerate(bars))])
    e = Engine(feed, venue, acct, BaseStrategy(), EngineConfig())
    e.run()
    assert [r.ts_ns for r in e.equity] == [0, 1]
    with pytest.raises(TypeError, match="订单簿"):
        e.ctx.book("sh.600000")


def _bar_event(b: DailyBar, i: int) -> MarketEvent:
    from ticktrace.backtest.events import BarEvent

    # 前两根同一时刻
    return BarEvent(min(i, 1), b)


def test_negative_config_rejected() -> None:
    with pytest.raises(ValueError, match="不能为负"):
        EngineConfig(order_latency_ns=-1)


def test_no_system_clock_during_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """G5：引擎、撮合、Feed、策略运行期间调用任何时钟函数都会失败。"""
    feed = RawFeed([FIXTURES / "okx_btcusdt_sample.jsonl.gz"], insts=["BTC-USDT"], root=FIXTURES)
    acct = Account.open(10**5 * SCALE * SCALE, {"BTC-USDT": 2 * 10**6})
    m = Matcher(["BTC-USDT"], acct, CryptoMatcherConfig())
    params = MarketMakerParams("BTC-USDT", 10**5, 2 * 10**6, 5 * 10**5, 3 * 10**5, 500_000_000)
    e = Engine(feed, m, acct, MarketMaker(params), EngineConfig(10**7, 10**9))

    def boom(*_: object) -> float:
        raise AssertionError("回测运行期间读取了系统时钟")

    class NoClock(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> NoClock:
            raise AssertionError("回测运行期间读取了系统时钟")

    for name in ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns"):
        monkeypatch.setattr(time, name, boom)
    monkeypatch.setattr(dt, "datetime", NoClock)
    stats = e.run()
    monkeypatch.undo()
    assert stats.total > 10_000
    assert len(e.fills) > 0
    assert acct.conserved()
